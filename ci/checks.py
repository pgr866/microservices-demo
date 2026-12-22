#!/usr/bin/env python3
"""Check, without a cluster nor an account, everything that is deployed, run against it or created in Azure.

Each check says what it looked at, and fails if that is less than what there is: a validator that knows no
schema, a policy that reaches no pod or a linter that reads no file end well and have checked nothing. What each
one sees and what only a cluster can say are in docs/notas/ci-platform.md.

    ci/run.sh                     # every check
    ci/run.sh linter plans        # only these

It runs in the image of ci/Dockerfile, which has its tools. In /cache it keeps what it downloads (the charts, the
schemas of Kubernetes and the providers of Terraform), and --summary <file> adds the table to it. Exit code: 0 if every
check passed, and 1 if one didn't.
"""
import argparse
import collections
import concurrent.futures
import contextlib
import copy
import fnmatch
import functools
import io
import json
import math
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import tomllib

REPO = pathlib.Path.cwd()
HERE = pathlib.Path(__file__).resolve().parent
CACHE = pathlib.Path("/cache") if os.path.isdir("/cache") else pathlib.Path(tempfile.mkdtemp())
WORK = pathlib.Path(tempfile.mkdtemp())
OVERLAYS = REPO / "kustomize/overlays"
# The version of the cluster: that of its nodes.
KUBERNETES = re.search(r"kindest/node:v([\d.]+)", (REPO / "kind/cluster.yaml").read_text())[1]
# The schemas of Kubernetes, made from its API by the authors of kubeconform. By commit, not by branch.
SCHEMAS = ("https://raw.githubusercontent.com/yannh/kubernetes-json-schema/"
           "e62c03bd5a52fd34ff6ac28d083e2a300e0ae7c1/{{.NormalizedKubernetesVersion}}-standalone-strict/"
           "{{.ResourceKind}}{{.KindSuffix}}.json")


class Failed(Exception):
    """What is wrong, a line for each thing."""

    def __init__(self, *messages):
        super().__init__("\n".join(messages))
        self.messages = messages


def run(*command, **kwargs):
    return subprocess.run([str(c) for c in command], capture_output=True, text=True, **kwargs)


def objects(text):
    """The objects of a YAML file, as dicts. kubectl is the YAML parser: it takes a label that isn't there from
    each object, which changes nothing, and writes them as JSON."""
    if not re.search(r"^kind:", text, re.MULTILINE):
        return []
    out = run("kubectl", "label", "--local", "-f", "-", "ci-", "-o", "json", input=text)
    if out.returncode:
        raise Failed(out.stderr.strip())
    found, decoder, i = [], json.JSONDecoder(), 0
    while i < len(out.stdout.rstrip()):
        obj, i = decoder.raw_decode(out.stdout, i)
        found.append(obj)
        while i < len(out.stdout) and out.stdout[i].isspace():
            i += 1
    return found


def name(obj):
    return f"{obj['kind']} {obj['metadata'].get('name')}"


def relative(path):
    return str(path.relative_to(REPO))


def once(function):
    """What several checks need, done once. If it fails, the first of them says why, and the others only that they
    haven't looked at anything."""
    results, failures = {}, {}

    @functools.wraps(function)
    def wrapper(*args):
        if args in failures:
            raise Failed(f"Not looked at: it needs what has already failed ({failures[args]})")
        if args not in results:
            try:
                results[args] = function(*args)
            except Failed as failure:
                failures[args] = failure.messages[0].splitlines()[0][:100]
                raise
        return results[args]
    return wrapper


@once
def kustomizations():
    """Every folder that kubectl apply -k or Argo CD take, with what it renders. Those of kind/lab are broken on
    purpose, and a Component only renders inside of something else."""
    rendered, wrong = {}, []
    for path in sorted(REPO.glob("**/kustomization.yaml")):
        if "kind/lab" in str(path) or "kind: Component" in path.read_text():
            continue
        out = run("kubectl", "kustomize", path.parent)
        if out.returncode:
            wrong.append(f"{relative(path.parent)} doesn't render: {out.stderr.strip()}")
        elif not out.stdout.strip():
            wrong.append(f"{relative(path.parent)} renders nothing")
        else:
            rendered[relative(path.parent)] = out.stdout
    if wrong:
        raise Failed(*wrong)
    return rendered


@once
def scenarios():
    return {p.name: kustomizations()[relative(p)] for p in sorted(OVERLAYS.iterdir())}


@once
def applications(aks=False):
    """The applications of Argo CD: the files applied by hand, and what the two charts of argocd/ give, in kind or in
    AKS."""
    found = []
    for path in sorted([*REPO.glob("argocd/*.yaml"), *REPO.glob("argocd/lab/*.yaml")]):
        found += objects(path.read_text())
    for chart in ("tools", "scenarios"):
        # In AKS, as in the second session: with C as production, so that the entrance is there, with its public address and
        # Let's Encrypt, and what it reserves is counted. Without one, in AKS there is no entrance at all (ADR 0030).
        production = ["--set", "production=boutique-c"] if aks and chart == "scenarios" else []
        out = run("helm", "template", chart, REPO / "argocd" / chart, "--set", f"aks={str(aks).lower()}", *production)
        if out.returncode:
            raise Failed(f"argocd/{chart}: {out.stderr.strip()}")
        found += objects(out.stdout)
    return found


def pull(repo, chart, version):
    """A chart from the repository of its authors, or from the cache: a version never changes."""
    path = CACHE / "charts" / f"{chart}-{version}.tgz"
    if path.exists():
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    for wait in (5, 20, 0):
        # Into a folder of its own first: a download cut halfway never gets into the cache.
        with tempfile.TemporaryDirectory(dir=path.parent) as folder:
            out = run("helm", "pull", chart, "--repo", repo, "--version", version, "--destination", folder)
            if out.returncode == 0:
                next(pathlib.Path(folder).glob("*.tgz")).rename(path)
                return path
        time.sleep(wait)
    raise Failed(f"The chart {chart} {version} couldn't be downloaded from {repo}, so nobody has looked at it. "
                 f"If it isn't a version that doesn't exist, run the job again. {out.stderr.strip()[-200:]}")


def template(chart, release, namespace, values):
    flags = [flag for v in values for flag in ("--values", v)]
    out = run("helm", "template", release, chart, "--namespace", namespace, "--include-crds",
              "--kube-version", KUBERNETES, *flags)
    if out.returncode:
        raise Failed(f"{release}: the chart doesn't render with {', '.join(map(str, values)) or 'its values'}: "
                     f"{out.stderr.strip()}")
    return out.stdout


OURS = "https://github.com/pgr866/microservices-demo.git"


def remote(repo, path, revision):
    """What kustomize gives of a folder of somebody else's repository at a tag, as Argo CD renders it; from the cache: a
    tag of a release isn't moved."""
    cached = CACHE / "remote" / f"{repo.rsplit('/', 1)[-1].removesuffix('.git')}-{path.replace('/', '-')}-{revision}.yaml"
    if cached.exists():
        return cached.read_text()
    cached.parent.mkdir(parents=True, exist_ok=True)
    for wait in (5, 20, 0):
        out = run("kubectl", "kustomize", f"{repo.removesuffix('.git')}//{path}?ref={revision}")
        if out.returncode == 0 and out.stdout.strip():
            cached.write_text(out.stdout)
            return out.stdout
        time.sleep(wait)
    raise Failed(f"{path} of {repo} at {revision} couldn't be downloaded, so nobody has looked at it: {out.stderr.strip()[-200:]}")


@once
def charts(aks=False):
    """What each chart gives with the values of this repository, as Argo CD renders it, in kind or in AKS: those of
    somebody else, and those of this repository that an application takes with values of its own (the entrance). And
    what a folder of somebody else's repository gives (the definitions of Gateway API), with no chart nor values. Argo CD
    itself goes too: it is installed by hand, with the version of kind/README.md."""
    found, rendered = {}, {}
    for app in applications(aks):
        if app["kind"] != "Application":
            continue
        spec, who = app["spec"], app["metadata"]["name"]
        for source in spec.get("sources", [spec.get("source", {})]):
            helm = source.get("helm", {})
            if "chart" in source:
                values = [REPO / v.removeprefix("$values/") for v in helm.get("valueFiles", [])]
                chart = pull(source["repoURL"], source["chart"], source["targetRevision"])
                found[who] = (chart, helm["releaseName"], spec["destination"]["namespace"],
                              values, spec.get("ignoreDifferences", []))
            elif source["repoURL"] == OURS and (REPO / source.get("path", "") / "Chart.yaml").exists() and "valuesObject" in helm:
                # A chart of this repository with values of its application: packed, as one of somebody else.
                folder = WORK / "local" / ("aks" if aks else "kind")
                folder.mkdir(parents=True, exist_ok=True)
                packed = run("helm", "package", REPO / source["path"], "--destination", folder)
                if packed.returncode:
                    raise Failed(f"{who}: {source['path']} can't be packed: {packed.stderr.strip()}")
                values = folder / f"{who}-values.yaml"
                values.write_text(json.dumps(helm["valuesObject"]))
                found[who] = (next(folder.glob(f"{pathlib.Path(source['path']).name}-*.tgz")), helm["releaseName"],
                              spec["destination"]["namespace"], [values], spec.get("ignoreDifferences", []))
            elif source["repoURL"] != OURS and "path" in source:
                rendered[who] = (remote(source["repoURL"], source["path"], source["targetRevision"]), None, None, None, [], None)
    version = re.search(r"helm install argocd argo/argo-cd --version (\S+)", (REPO / "kind/README.md").read_text())
    if not version:
        raise Failed("kind/README.md no longer says the version of the chart of Argo CD")
    if (terraform := re.search(r'version\s+= "([^"]+)" # as in kind',
                               (REPO / "terraform/modules/argocd/main.tf").read_text())) is None or terraform[1] != version[1]:
        raise Failed(f"Argo CD: kind/README.md installs the chart {version[1]}, and terraform/modules/argocd another one")
    chart = pull("https://argoproj.github.io/argo-helm", "argo-cd", version[1])
    found["argocd"] = (chart, "argocd", "argocd", [REPO / "kind/argocd-values.yaml"], None)
    return {app: (template(*how[:4]), *how) for app, how in found.items()} | rendered


# The checks. Each one gives what it looked at, or fails with what is wrong.

def check_render():
    """Every folder of Kustomize renders, and each scenario holds what its factors say"""
    rendered = kustomizations()
    # A file that no kustomization.yaml names is never applied, and nothing says so.
    forgotten = []
    for path in sorted(REPO.glob("**/kustomization.yaml")):
        text = path.read_text()
        for file in path.parent.glob("*.yaml"):
            if file != path and "kind/lab" not in str(path) and "\nkind: " in file.read_text() and not re.search(
                    rf"^\s*-\s+(path:\s+)?{re.escape(file.name)}\s*$", text, re.MULTILINE):
                forgotten.append(relative(file))
    # The Job of k6: k6/run.sh fills it in and creates it, once for each role.
    forgotten.remove("k6/job.yaml")
    if forgotten:
        raise Failed(*(f"{f}: no kustomization.yaml includes it, so it is never applied" for f in forgotten))
    out = run("python3", REPO / "kustomize/tests/check_render.py")
    print(out.stdout)
    if out.returncode:
        raise Failed(*(out.stdout.partition("FAILED:\n")[2] or out.stderr).strip().splitlines())
    return f"{len(rendered)} folders, {len(scenarios())} scenarios"


def without(obj, rules):
    """The object without what Argo CD is told to ignore when it compares it (ignoreDifferences)."""
    group = obj["apiVersion"].rpartition("/")[0]
    for rule in rules:
        if rule["kind"] != obj["kind"] or rule.get("group", "") != group:
            continue
        for pointer in rule.get("jsonPointers", []):
            *parents, last = pointer.strip("/").split("/")
            here = functools.reduce(lambda value, key: value.get(key, {}), parents, obj)
            here.pop(last, None)
        for path in rule.get("jqPathExpressions", []):
            obj = json.loads(run("jq", f"del({path})", input=json.dumps(obj), check=True).stdout)
    return obj


# The kinds of Kubernetes that belong to no namespace; those of a definition (CRD) say it in their scope.
CLUSTER_KINDS = {("", "Namespace"), ("", "PersistentVolume"), ("", "Node"), ("rbac.authorization.k8s.io", "ClusterRole"),
                 ("rbac.authorization.k8s.io", "ClusterRoleBinding"), ("apiextensions.k8s.io", "CustomResourceDefinition"),
                 ("apiregistration.k8s.io", "APIService"), ("scheduling.k8s.io", "PriorityClass"),
                 ("storage.k8s.io", "StorageClass"), ("networking.k8s.io", "IngressClass"), ("node.k8s.io", "RuntimeClass"),
                 *(("admissionregistration.k8s.io", k) for k in ("MutatingWebhookConfiguration", "ValidatingWebhookConfiguration",
                                                                  "ValidatingAdmissionPolicy", "ValidatingAdmissionPolicyBinding"))}


def outside(found, app, projects):
    """What a project doesn't let its application write, of the objects it gives: by kind, name and namespace."""
    project = projects.get(app["spec"]["project"], {})
    scoped = CLUSTER_KINDS | {(c["spec"]["group"], c["spec"]["names"]["kind"]) for c in found
                              if c["kind"] == "CustomResourceDefinition" and c["spec"].get("scope") == "Cluster"}
    allows = lambda rules, group, kind, name: any(r["group"] in (group, "*") and r["kind"] in (kind, "*") and
                                                fnmatch.fnmatch(name, r.get("name") or "*") for r in rules)
    problems = []
    for o in found:
        group, kind, name = o["apiVersion"].rpartition("/")[0], o["kind"], o["metadata"].get("name", "")
        if (group, kind) in scoped:
            if not allows(project.get("clusterResourceWhitelist", []), group, kind, name):
                problems.append(f"its project, {app['spec']['project']}, doesn't let it write the {kind} {name}")
            continue
        where = o["metadata"].get("namespace", app["spec"]["destination"]["namespace"])
        if not any(fnmatch.fnmatch(where, d["namespace"]) for d in project.get("destinations", [])):
            problems.append(f"its project, {app['spec']['project']}, doesn't let it write the {kind} {name} in {where}")
        elif "namespaceResourceWhitelist" in project and not allows(project["namespaceResourceWhitelist"], group, kind, name):
            problems.append(f"its project, {app['spec']['project']}, doesn't let it write a {kind} ({name})")
    return problems


def check_argocd():
    """Each application of Argo CD is within its project, and each chart gives the same twice"""
    wrong, projects = [], {p["metadata"]["name"]: p["spec"] for p in applications() if p["kind"] == "AppProject"}
    apps = [a for a in applications() if a["kind"] == "Application"]
    for app in apps:
        spec, who = app["spec"], app["metadata"]["name"]
        project = projects.get(spec["project"], {"sourceRepos": [], "destinations": []})
        for source in spec.get("sources", [spec.get("source", {})]):
            if source["repoURL"] not in project["sourceRepos"]:
                wrong.append(f"{who}: its project, {spec['project']}, doesn't let it read {source['repoURL']}")
            if "path" in source and source["repoURL"] == OURS and not (REPO / source["path"]).is_dir():
                wrong.append(f"{who}: there is no {source['path']}")
        to = spec["destination"]["namespace"]
        if not any(re.fullmatch(d["namespace"].replace("*", ".*"), to) for d in project["destinations"]):
            wrong.append(f"{who}: its project, {spec['project']}, doesn't let it write in {to}")
    # And each object that a chart gives, in kind and in AKS: of a kind and in a namespace that its project lets it write.
    # Argo CD refuses the whole application otherwise, and only a cluster says so (cert-manager and kube-system, Task 10).
    for aks in (False, True):
        for who, (text, *_) in charts(aks).items():
            app = next((a for a in applications(aks) if a["kind"] == "Application" and a["metadata"]["name"] == who), None)
            if app is None:
                continue
            wrong += [f"{who}{' in AKS' if aks else ''}: {problem}" for problem in outside(objects(text), app, projects)]
    # In AKS the balancer of Azure probes each port of the entrance as istiod marks it, http or https: a GET of / that has to
    # answer 200. The entrance answers 301 by HTTP, and by HTTPS only to its own name: without a probe by TCP, Azure would let
    # nothing in, without a word (ADR 0030).
    gateways = [o for o in objects(charts(True)["entrance"][0]) if o["kind"] == "Gateway"]
    if not gateways:
        wrong.append("entrance: in AKS, with a scenario of production, there is no Gateway")
    for gateway in gateways:
        notes = gateway["spec"].get("infrastructure", {}).get("annotations", {})
        wrong += [f"entrance: in AKS the balancer of Azure would probe the port {listener['port']} by {listener['protocol']}, and take it for down: "
                  f"service.beta.kubernetes.io/port_{listener['port']}_health-probe_protocol: Tcp" for listener in gateway["spec"]["listeners"]
                  if notes.get(f"service.beta.kubernetes.io/port_{listener['port']}_health-probe_protocol") != "Tcp"]
    for group in (a for a in applications() if a["kind"] == "ApplicationSet"):
        listed = {e["overlay"] for e in group["spec"]["generators"][0]["list"]["elements"]}
        if listed != set(scenarios()):
            wrong.append(f"The ApplicationSet and kustomize/overlays differ: {listed ^ set(scenarios())}")
    # Argo CD renders each chart again with every commit. One that gives something else each time, as a
    # certificate or a password made up on the spot, restarts its tool with a commit that changes a README
    # (fault 45). Argo CD itself is out of it: it is installed by hand, once.
    for app, (first, *how, ignored) in charts().items():
        if ignored is None:
            continue
        twice = [{name(o): without(o, ignored) for o in objects(text) if o["kind"] != "CustomResourceDefinition"}
                 for text in (first, template(*how))]
        for key in sorted(twice[0].keys() | twice[1].keys()):
            if twice[0].get(key) != twice[1].get(key):
                wrong.append(f"{app}: {key} is different each time that the chart is rendered, and nothing tells "
                             "Argo CD to ignore it (fault 45)")
    if wrong:
        raise Failed(*wrong)
    return f"{len(apps)} applications, {len(charts()) - 1} charts rendered twice"


# Where a chart takes whatever it is given, to write it as it is in a file of its tool or in a selector: what is
# wrong in them, only the tool can say.
ANYTHING = {"cm", "grafana.ini", "matchLabels", "meshConfig", "params"}


def to_dict(values):
    """The text of a file of values as a dict. Helm is the YAML parser: a chart that only prints its values."""
    with tempfile.TemporaryDirectory() as folder:
        chart = pathlib.Path(folder)
        (chart / "templates").mkdir()
        (chart / "Chart.yaml").write_text("apiVersion: v2\nname: values\nversion: 0.0.0\n")
        (chart / "templates/values.yaml").write_text("values: {{ .Values | toJson | quote }}\n")
        (chart / "given.yaml").write_text(values)
        out = run("helm", "template", "values", chart, "--values", chart / "given.yaml")
    if out.returncode:
        raise Failed(out.stderr.strip())
    return json.loads(json.loads(re.search(r'^values: (".*")$', out.stdout, re.MULTILINE)[1]))


def merge(into, values):
    for key, value in values.items():
        if isinstance(value, dict) and isinstance(into.get(key), dict):
            merge(into[key], value)
        else:
            into.setdefault(key, value)


def accepted(chart):
    """The values that a chart has, with those of the charts inside of it, each under its name."""
    values = {}
    with tarfile.open(chart) as files:
        for file in sorted((f for f in files.getnames() if f.endswith("/values.yaml")), key=len):
            mine = to_dict(files.extractfile(file).read().decode())
            if "_internal_defaults_do_not_set" in mine:     # istiod, which also takes them under pilot, as before
                mine = mine["_internal_defaults_do_not_set"]
                mine["pilot"] = dict(mine)
            for parent in reversed(file.split("/")[2:-1:2]):
                mine = {parent: mine}
            merge(values, mine)
    return values


def unknown(given, values, path=""):
    for key, value in given.items():
        if key in ANYTHING:
            continue
        if key not in values:
            yield f"{path}{key}"
        elif isinstance(value, dict) and isinstance(values[key], dict) and values[key]:
            yield from unknown(value, values[key], f"{path}{key}.")


def check_values():
    """Each value of kind/*-values.yaml and aks/*-values.yaml is one that its chart has"""
    wrong, looked = [], []
    # In AKS each chart takes those of kind, and its own on top; and in kind, those of what only kind has (metrics-server).
    for _, chart, _, _, files, _ in [*charts(True).values(), *charts().values()]:
        for file in files:
            if file in looked:
                continue
            looked.append(file)
            # Helm takes one that the chart doesn't have, and does nothing with it.
            wrong += [f"{relative(file)}: the chart has no {value}, and nothing is done with it"
                      for value in unknown(to_dict(file.read_text()), accepted(chart))]
    if left := {*REPO.glob("kind/*-values.yaml"), *REPO.glob("aks/*")} - {*looked, REPO / "kind/cilium-values.yaml"}:
        wrong.append(f"No chart takes {', '.join(sorted(map(relative, left)))}")
    if wrong:
        raise Failed(*wrong)
    return f"{len(looked)} files"


def closed(schema):
    """The schema of a definition (CRD) with no other fields than those that it names. A definition doesn't say so,
    and without it a misspelled field would be one more."""
    if isinstance(schema, list):
        return [closed(s) for s in schema]
    if not isinstance(schema, dict):
        return schema
    schema = {key: {k: closed(v) for k, v in value.items()} if key == "properties" else closed(value)
              for key, value in schema.items()}
    if schema.get("x-kubernetes-int-or-string"):
        return {"type": ["string", "integer"]}
    if "properties" in schema and not schema.get("x-kubernetes-preserve-unknown-fields"):
        schema.setdefault("additionalProperties", False)
    return schema


def job():
    """The Job of k6 as k6/run.sh creates it, with any values."""
    values = {"ROLE": "load", "RUN": "ci-1", "TARGET": "boutique-a", "SCRIPT": "load.js", "RATE": "20",
              "WARMUP": "3m", "DURATION": "5m", "CPU": "1", "RESERVED": "250m", "MEMORY": "1Gi"}
    text = (REPO / "k6/job.yaml").read_text()
    for blank in re.search(r"envsubst '([^']+)'", (REPO / "k6/run.sh").read_text())[1].split():
        text = text.replace("${%s}" % blank.strip("$"), values.get(blank.strip("$"), ""))
    if left := re.findall(r"\$\{\w+\}", text):
        raise Failed(f"k6/job.yaml: k6/run.sh doesn't fill in {', '.join(left)}")
    return text


def alone():
    """What is created apart from any kustomization: the Jobs, the pods and experiments of each run, and the autoscaler of
    the demo."""
    files = [*REPO.glob("isolation/*.yaml"), *REPO.glob("chaos/*.yaml"), *REPO.glob("chaos/lab/*.yaml"), *REPO.glob("autoscaling/*.yaml")]
    return {"k6/job.yaml": job()} | {relative(f): f.read_text() for f in sorted(files)}


def check_schemas():
    """Each field of each object is one that its kind has, with a value that it takes"""
    folder, known = WORK / "schemas", set()
    for rendered, *_ in charts().values():
        for crd in objects(rendered):
            if crd["kind"] != "CustomResourceDefinition":
                continue
            group, kind = crd["spec"]["group"], crd["spec"]["names"]["kind"]
            (folder / group).mkdir(parents=True, exist_ok=True)
            for version in crd["spec"]["versions"]:
                schema = closed(version["schema"]["openAPIV3Schema"])
                # Those of every object, which a definition doesn't repeat.
                schema["properties"] |= {"apiVersion": {"type": "string"}, "kind": {"type": "string"},
                                         "metadata": {"type": "object"}}
                (folder / group / f"{kind.lower()}_{version['name']}.json").write_text(json.dumps(schema))
                known.add((group, kind))
    # Each text with how many objects it has.
    sources = {path: (text, len(objects(text))) for path, text in (kustomizations() | alone()).items()}
    sources["argocd"] = written(applications())
    # The policies that believe a job of the CD, also when they are still a lab (ci/jobs.toml).
    sources |= {f: (text := (REPO / f).read_text(), len(objects(text))) for f in policies_of(tomllib.loads((HERE / "jobs.toml").read_text()))}
    # What the charts give too: a value of ours that the chart takes and Kubernetes doesn't.
    for where in (False, True):
        for app, rendered in charts(where).items():
            if where and rendered[0] == charts()[app][0]:
                continue        # the same as in kind
            sources[f"chart {app}{' in AKS' if where else ''}"] = written(
                [o for o in objects(rendered[0]) if o["kind"] != "CustomResourceDefinition"])
    sources["argocd in AKS"] = written(applications(True))
    wrong, total = [], collections.Counter()
    for source, (text, sent) in sources.items():
        out = run("kubeconform", "-strict", "-summary", "-output", "json", "-kubernetes-version", KUBERNETES,
                  "-cache", cache_of_schemas(), "-schema-location", SCHEMAS,
                  "-schema-location", f"{folder}/{{{{.Group}}}}/{{{{.ResourceKind}}}}_{{{{.ResourceAPIVersion}}}}.json",
                  "-", input=text)
        try:
            report = json.loads(out.stdout)
        except json.JSONDecodeError:
            raise Failed(f"{source}: {out.stderr.strip() or out.stdout.strip()}") from None
        for r in report.get("resources") or []:
            details = "; ".join(f"{e['path']}: {e['msg']}" for e in r.get("validationErrors") or []) or r["msg"]
            wrong.append(f"{source}: {r['kind']} {r['name']}: {details}")
        # Every one of them, and none skipped: what it doesn't know, it hasn't looked at.
        summary = report["summary"]
        total["valid"] += summary["valid"]
        if summary["skipped"] or sum(summary.values()) != sent:
            wrong.append(f"{source}: it has {sent} objects and kubeconform says {summary}")
    if wrong:
        raise Failed(*wrong)
    return f"{total['valid']} objects, {len(known)} kinds of the tools"


def written(these):
    return "\n---\n".join(map(json.dumps, these)), len(these)


def cache_of_schemas():
    folder = CACHE / "schemas"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def check_linter():
    """kube-linter finds what it has to find (ci/kube-linter.toml), and nothing else"""
    plan = tomllib.loads((HERE / "kube-linter.toml").read_text())
    folder = WORK / "linter"
    folder.mkdir()
    for scenario, text in scenarios().items():
        (folder / f"{scenario}.yaml").write_text(text)
    e2e = kustomizations()["e2e"]
    (folder / "runs.yaml").write_text("\n---\n".join([e2e, *(t for f, t in alone().items() if "chaos" not in f)]))
    out = run("kube-linter", "lint", folder, "--format", "json", "--include", ",".join(plan["also"]))
    try:
        reports = json.loads(out.stdout)["Reports"] or []
    except json.JSONDecodeError:
        raise Failed(f"kube-linter didn't run: {out.stderr.strip()}") from None
    found = collections.defaultdict(list)
    for r in reports:
        where, what = pathlib.Path(r["Object"]["Metadata"]["FilePath"]).stem, r["Object"]["K8sObject"]
        found[r["Check"], where].append(f"{what['GroupVersionKind']['Kind']} {what['Name']}: "
                                        f"{r['Diagnostic']['Message']}")
    expected = {(check, where): number for e in plan["expected"] for check in e["checks"]
                for where, number in e["found"].items()}
    wrong = []
    for key in sorted(found.keys() | expected.keys()):
        (check, where), number = key, len(found.get(key, []))
        if number > expected.get(key, 0):
            these = "; ".join(found[key][:3]) + ("..." if number > 3 else "")
            wrong.append(f"{where}: {check}: {number} found and {expected.get(key, 0)} expected: {these}. Either it "
                         "is fixed, or it goes in ci/kube-linter.toml with its reason")
        elif number < expected[key]:
            wrong.append(f"{where}: {check}: {number} found and {expected[key]} expected. Either it didn't look, or "
                         "there is one exception too many in ci/kube-linter.toml")
    if wrong:
        raise Failed(*wrong)
    each = collections.Counter()
    for (_, where), these in found.items():
        each[where] += len(these)
    return "what was expected: " + ", ".join(f"{where} {each[where]}" for where in sorted(each))


def kyverno(policies, resources, namespaces):
    """How many pass and how many fail, of the policies over the pod of each object."""
    values = WORK / "namespaces.yaml"
    values.write_text(json.dumps({"apiVersion": "cli.kyverno.io/v1alpha1", "kind": "Values", "namespaceSelector": [
        {"name": n["metadata"]["name"], "labels": n["metadata"].get("labels", {})} for n in namespaces]}))
    file = WORK / "kyverno.yaml"
    file.write_text(resources)
    out = run("kyverno", "apply", policies, "--resource", file, "--values-file", values)
    numbers = re.search(r"pass: (\d+), fail: (\d+), warn: (\d+), error: (\d+), skip: (\d+)", out.stdout)
    if not numbers:
        raise Failed(f"Kyverno didn't run: {out.stderr.strip() or out.stdout.strip()}")
    passed, failed, _, errors, _ = map(int, numbers.groups())
    return passed, failed + errors, out.stdout.strip()


def check_kyverno():
    """The policies of Kyverno let in each pod of B and D, look at none of the others, and refuse a bad one"""
    policies = WORK / "policies.yaml"
    every = objects(kustomizations()["kustomize/policies"])
    # The one that asks for the signature of the images can't be tried without the registry: published checks the
    # signatures, and jobs what it asks and whom it believes.
    policies.write_text(written([p for p in every if p["kind"] == "ValidatingPolicy"])[0])
    number, wrong, looked = sum(p["kind"] == "ValidatingPolicy" for p in every), [], 0
    # Without a cluster, one that only warns and one that refuses look the same. And if Kyverno doesn't answer, a
    # policy with Ignore lets everything in.
    for policy in every:
        how = policy["spec"].get("validationActions"), policy["spec"].get("failurePolicy")
        if how != (["Deny"], "Fail"):
            wrong.append(f"{name(policy)}: its actions are {how[0]} and its failurePolicy {how[1]}: it refuses nothing, "
                         "or not always")
    # As Argo CD deploys them: the images, by their digest, are those of the registry.
    for scenario, text in deployed().items():
        these = objects(text)
        namespaces = [o for o in these if o["kind"] == "Namespace"]
        on = any(n["metadata"]["labels"].get("security") == "on" for n in namespaces)
        expected = number * sum(o["kind"] in ("Deployment", "Job") for o in these) if on else 0
        passed, failed, said = kyverno(policies, text, namespaces)
        looked += passed
        if failed:
            wrong.append(f"{scenario}: Kyverno would refuse it: " + " ".join(
                line for line in said.splitlines() if line.startswith(("policy", "1 -"))))
        elif passed != expected:
            wrong.append(f"{scenario}: {passed} checks of the policies over its pods and there should be {expected}")
    # Without it, a policy that lets everything in would be the best of all.
    bad = (HERE / "refused-pod.yaml").read_text()
    namespace = {"metadata": {"name": "refused", "labels": {"security": "on"}}}
    passed, failed, said = kyverno(policies, bad, [namespace])
    if (passed, failed) != (0, number):
        wrong.append(f"ci/refused-pod.yaml breaks the {number} policies, and {failed} refuse it: {said}")
    if wrong:
        raise Failed(*wrong)
    return f"{number} policies, {looked} times over a pod, and a bad pod refused by each; and the one of the signature, apart"


TERRAFORM = REPO / "terraform"


def terraform(folder, *command):
    """Terraform in one of the folders of terraform/, without writing in it."""
    plugins = CACHE / "terraform"
    plugins.mkdir(parents=True, exist_ok=True)
    return run("terraform", f"-chdir={TERRAFORM / folder}", *command, env=os.environ | {
        "TF_DATA_DIR": str(WORK / "terraform" / folder), "TF_PLUGIN_CACHE_DIR": str(plugins), "TF_IN_AUTOMATION": "1",
        "CHECKPOINT_DISABLE": "1"})


def diagnostics(found):
    """The errors of Terraform, each in a line."""
    for d in found:
        if d["severity"] == "error":
            yield f"{d['summary']}. {d.get('detail', '')}".replace("\n", " ").strip()


def declared(folder):
    """What is wrong in what a folder says of itself: the versions of its providers, and where its state is."""
    text = "\n".join(p.read_text() for p in sorted((TERRAFORM / folder).glob("*.tf")))
    # The file of the fingerprints keeps the version also if a range is asked for, until somebody updates it.
    block = re.search(r"^  required_providers \{\n(.*?)^  \}", text, re.DOTALL | re.MULTILINE)
    providers = re.findall(r"^    (\w+) = \{(.*?)^    \}", block[1] if block else "", re.DOTALL | re.MULTILINE)
    if not providers:
        yield "it doesn't say which providers it needs, nor their versions"
    for provider, how in providers:
        version = re.search(r'version\s*=\s*"([^"]*)"', how)
        if not version or not re.fullmatch(r"\d+\.\d+\.\d+", version[1]):
            yield (f"the version of {provider} is «{version[1] if version else 'any'}»: it has to be a single one, or a new one "
                   "can change a default the day that somebody updates it, and with it what is measured")
    # Two folders with the same one would take each other's things for leftovers, and delete them.
    if (key := re.search(r'backend "azurerm" \{.*?key\s*=\s*"([^"]*)"', text, re.DOTALL)) and key[1] != f"{folder}.tfstate":
        yield f"its state is in {key[1]}, which isn't its own: it has to be {folder}.tfstate"


@once
def planned():
    """What each folder of terraform/ would create, with what the first of its tests makes up for what only Azure knows,
    and what is wrong with them."""
    plans, wrong = {}, []
    for folder in sorted({str(p.parent.relative_to(TERRAFORM)) for p in TERRAFORM.glob("**/*.tf")
                          if ".terraform" not in p.parts}):
        for wait in (5, 20, 0):
            # With the versions and the fingerprints that are written down, or not at all.
            out = terraform(folder, "init", "-backend=false", "-input=false", "-no-color", "-lockfile=readonly")
            if out.returncode == 0 or "Failed to" not in out.stderr:
                break
            time.sleep(wait)
        if out.returncode:
            wrong.append(f"terraform/{folder}: {' '.join(re.sub(r'[│╷╵]', '', out.stderr).split())[:400]}")
            continue
        wrong += [f"terraform/{folder}: {w}" for w in declared(folder)]
        found = json.loads(terraform(folder, "validate", "-json").stdout)
        if not found["valid"]:
            wrong += [f"terraform/{folder}: {d}" for d in diagnostics(found["diagnostics"])]
            continue
        if not list((TERRAFORM / folder).glob("tests/*.tftest.hcl")):
            continue
        events = [json.loads(line) for line in terraform(folder, "test", "-json", "-verbose").stdout.splitlines()]
        # What a test asks to be refused is told as an error too, and the test passes.
        passed = {e["@testrun"] for e in events if e["type"] == "test_run" and e["test_run"].get("status") == "pass"}
        for event in events:
            if event["type"] == "diagnostic" and event.get("@testrun") not in passed:
                wrong += [f"terraform/{folder}: {event.get('@testrun', 'its tests')}: {d}" for d in diagnostics([event["diagnostic"]])]
        summary = next((e["test_summary"] for e in events if e["type"] == "test_summary"), {"status": "none"})
        plan = next((e["test_plan"]["resource_changes"] for e in events if e["type"] == "test_plan"), None)
        if summary["status"] != "pass":
            if not any(w.startswith(f"terraform/{folder}: ") for w in wrong):
                wrong.append(f"terraform/{folder}: its tests end with «{summary['status']}», and don't say why")
        elif plan is None:
            wrong.append(f"terraform/{folder}: none of its tests plans anything")
        else:
            plans[folder] = ({r["address"]: r["change"]["after"] for r in plan if r["change"]["actions"] == ["create"]},
                             summary["passed"])
    return plans, wrong


def check_terraform():
    """Each folder of terraform/ is valid for its provider, passes its tests, and creates what its list says"""
    plans, wrong = planned()
    wrong = list(wrong)
    out = run("terraform", "fmt", "-check", "-recursive", TERRAFORM)
    wrong += [f"{line.replace(str(REPO) + '/', '')}: not formatted (terraform fmt -recursive terraform)"
              for line in out.stdout.splitlines()]
    expected = {k: v for k, v in tomllib.loads((HERE / "terraform.toml").read_text()).items() if isinstance(v, dict) and "creates" in v}
    for folder, (plan, _) in plans.items():
        if folder not in expected:
            wrong.append(f"terraform/{folder}: it isn't in ci/terraform.toml")
            continue
        for extra in sorted(plan.keys() - set(expected[folder]["creates"])):
            wrong.append(f"terraform/{folder} creates {extra}, and it isn't on its list. What is in that folder lives "
                         f"{expected[folder]['lives']}. If it belongs there, it goes in ci/terraform.toml")
        for missing in sorted(set(expected[folder]["creates"]) - plan.keys()):
            wrong.append(f"terraform/{folder}: ci/terraform.toml says that it creates {missing}, and it doesn't")
    if not wrong and (missing := expected.keys() - plans.keys()):
        wrong.append(f"Nobody has looked at {', '.join(sorted(missing))}")
    # What is tried in kind has to be what there is in AKS (ADR 0001).
    if "cluster" in plans:
        cluster = plans["cluster"][0]["azurerm_kubernetes_cluster.this"]
        network, kind = cluster["network_profile"][0], (REPO / "kind/cluster.yaml").read_text()
        for what, here, there in (
                ("Kubernetes", cluster["kubernetes_version"], KUBERNETES),
                ("the addresses of the pods", network["pod_cidr"], re.search(r"podSubnet: (\S+)", kind)[1]),
                ("the addresses of the Services", network["service_cidr"], re.search(r"serviceSubnet: (\S+)", kind)[1])):
            if here != there:
                wrong.append(f"terraform/cluster: {what}: {here}, and in kind, {there}")
    # The Job that deletes what Argo CD wrote by itself, before it goes, runs the kubectl of the CI: the version of the cluster.
    kubectl = re.compile(r"registry\.k8s\.io/kubectl:[^\s\"]+")
    if kubectl.findall((TERRAFORM / "modules/argocd/main.tf").read_text()) != kubectl.findall((REPO / "ci/Dockerfile").read_text()):
        wrong.append("terraform/modules/argocd: the kubectl of the Job that deletes what is left isn't that of ci/Dockerfile, by its digest")
    if wrong:
        raise Failed(*wrong)
    return f"{sum(len(plan) for plan, _ in plans.values())} resources, {sum(n for _, n in plans.values())} tests"


# The role that somebody else can be given, by the number that Azure has for it.
ROLES = {"4d97b98b-1d4f-4787-a291-c67834d212e7": "Network Contributor"}


def check_identifiers():
    """No identifier of an account, which Azure writes everywhere, is in what is public"""
    # Those that are the same for everybody: the roles of Azure, the application of Microsoft that every AKS with Entra ID
    # believes (azure/infra.py, AKS), and one of a test of frontend.
    known, wrong, looked = {*ROLES, "6dae42f8-4368-4678-94ff-3960e28e3630", "12345678-1234-1234-1234-123456789123"}, [], 0
    for folder in ("*", ".github/**/*", "aks/*", "argocd/**/*", "azure/**/*", "campaign/**/*", "ci/*", "docs/**/*", "kind/**/*", "kustomize/**/*",
                   "terraform/**/*"):
        for path in sorted(REPO.glob(folder)):
            if not path.is_file() or ".terraform" in path.parts or ".tfstate" in path.name or path.suffix in (".png", ".pyc"):
                continue
            looked += 1
            for number in re.findall(r"\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b", path.read_text(errors="replace").lower()):
                if number not in known and not number.startswith("00000000-0000-0000-0000-"):
                    wrong.append(f"{relative(path)}: {number[:4]}…: it looks like the number of a subscription, a directory or somebody")
    if wrong:
        raise Failed(*wrong)
    return f"{looked} files"


def check_scanner():
    """Trivy finds in terraform/ what it has to find (ci/terraform.toml), and nothing else"""
    # Only the files of the repository: .terraform, if there is one, has what others wrote.
    folder = WORK / "scanner"
    shutil.copytree(TERRAFORM, folder, ignore=shutil.ignore_patterns(".terraform", "*.tfstate*", "tests"))
    # With the rules of its image: those that it would download change from one day to the next (ADR 0015).
    out = run("trivy", "config", "--quiet", "--skip-check-update", "--cache-dir", WORK / "trivy", "--format", "json", folder)
    try:
        results = json.loads(out.stdout).get("Results") or []
    except json.JSONDecodeError:
        raise Failed(f"Trivy didn't run: {out.stderr.strip()}") from None
    found = {(m["ID"], r["Target"]): f"{m['Title']} ({m['Severity'].lower()})"
             for r in results for m in r.get("Misconfigurations") or []}
    expected = {(f["id"], f["where"]) for f in tomllib.loads((HERE / "terraform.toml").read_text())["finding"]}
    wrong = [f"terraform/{where}: {i}: {found[i, where]}. Either it is fixed, or it goes in ci/terraform.toml with its reason"
             for i, where in sorted(found.keys() - expected)]
    wrong += [f"terraform/{where}: {i} isn't found any more. Either it didn't look, or there is one exception too many in "
              "ci/terraform.toml" for i, where in sorted(expected - found.keys())]
    if wrong:
        raise Failed(*wrong)
    return f"the {len(found)} that were expected"


@once
def bootstrapped():
    """An Azure that isn't there (fake_azure.py), after running terraform/bootstrap.sh in it twice: with what it is asked,
    the file where it remembers, and what the script said."""
    folder = WORK / "bootstrap"
    (folder / "bin").mkdir(parents=True)
    for name in ("az", "gh"):
        shutil.copy(HERE / "fake_azure.py", folder / "bin" / name)
        (folder / "bin" / name).chmod(0o755)
    shutil.copy(TERRAFORM / "bootstrap.sh", folder)
    env = os.environ | {"PATH": f"{folder / 'bin'}:{os.environ['PATH']}", "FAKE_AZURE": str(folder / "azure.json")}
    # As Azure is since the first session: with the group of the registry of Azure, which nothing uses any more (ADR 0027),
    # and the permission of the identity of GitHub in it, to give.
    az = lambda *words: run(folder / "bin" / "az", *words, "--output", "none", env=env, check=True)
    az("group", "create", "--name", "boutique-registry", "--location", "spaincentral")
    az("role", "assignment", "create", "--assignee-object-id", "00000000-0000-0000-0000-000000000004", "--assignee-principal-type",
       "ServicePrincipal", "--role", "Role Based Access Control Administrator", "--scope",
       "/subscriptions/00000000-0000-0000-0000-000000000001/resourceGroups/boutique-registry")
    runs = [run("bash", folder / "bootstrap.sh", env=env) for _ in range(2)]
    for i, out in enumerate(runs, 1):
        if out.returncode:
            raise Failed(f"It stops the {'first' if i == 1 else 'second'} time: {out.stderr.strip() or out.stdout[-300:]}")
    return env, folder / "azure.json", runs


def check_bootstrap():
    """terraform/bootstrap.sh, twice on an Azure that isn't there: only its permissions, and nothing the second time"""
    _, memory, runs = bootstrapped()
    wrong = []
    for out in runs:
        if "00000000-" in out.stdout + out.stderr:
            wrong.append("It prints an identifier of the account")
    wrong += [f"Run again, it creates it again: {line.split(maxsplit=1)[1]}"
              for line in runs[1].stdout.splitlines() if line.startswith("  created")]
    azure, given = json.loads(memory.read_text()), []
    # Azure believes whatever job of GitHub signs with one of these. The environment is where the author is asked.
    if azure["credentials"] != ["repo:owner@1/repository@2:environment:azure"] or azure["branches"] != ["main"]:
        wrong.append(f"It trusts {azure['credentials']}, from {azure['branches']}, and it has to be only the jobs of the "
                     "environment azure, from main")
    if azure["locks"] != ["state"]:
        wrong.append("Nothing stops the state from being deleted: its group has no lock")
    if "boutique-registry" in azure["groups"] or "deleted  group boutique-registry" not in runs[0].stdout:
        wrong.append("The group of the registry of Azure, from before, is still there, with a permission of the identity of GitHub")
    for p in azure["permissions"]:
        who = p["who"], p["roleDefinitionName"], p["scope"].split("/")[-1]
        condition = p["condition"]
        roles = {ROLES.get(number, number) for number in re.findall(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", condition)}
        # Both for what it gives and for what it takes away, and only to machines.
        if condition and not (condition.count("GuidEquals") == condition.count("{'ServicePrincipal'}") == 2
                              and "/write'" in condition and "/delete'" in condition):
            wrong.append(f"{' '.join(who)}: its condition leaves something out: {condition}")
        given.append((*who, " or ".join(sorted(roles))))
    expected = [(p["who"], p["role"], p["where"], p.get("may_give", ""))
                for p in tomllib.loads((HERE / "terraform.toml").read_text())["permission"]]
    said = lambda p: f"{p[0]}: {p[1]}, in {p[2]}" + (f", to give {p[3]}" if p[3] else "")
    wrong += [f"It gives a permission that isn't in ci/terraform.toml: {said(p)}" for p in given if p not in expected]
    wrong += [f"It doesn't give one that is in ci/terraform.toml: {said(p)}" for p in expected if p not in given]
    if wrong:
        raise Failed(*wrong)
    return f"{len(given)} permissions, and nothing new the second time"


def workflows():
    """Each workflow of GitHub Actions, as a dict. «on» is a yes in YAML, for some."""
    for path in sorted(REPO.glob(".github/workflows/*.y*ml")):
        written = to_dict(path.read_text())
        written["on"] = written.get("on", written.get("true", {}))
        yield path.name, written


# What can be different in what GitHub and Azure say (fake_infra.py), the question of azure/infra.py that has to notice it, and
# a word of why.
OVER = f"/subscriptions/{'0' * 8}-0000-0000-0000-{'0' * 11}1"
DOOR = {
    "a job that can't ask for the paper": ("paper", "id-token: write", lambda w: w.env.pop("ACTIONS_ID_TOKEN_REQUEST_URL")),
    "a job without the environment": ("paper", "isn't a job of the environment", lambda w: setattr(w, "subject", "repo:owner@1/repository@2:ref:refs/heads/main")),
    "another branch, that the environment lets in": ("paper", "refs/heads/x", lambda w: setattr(w, "ref", "refs/heads/x")),
    "a job without the environment, with its secrets": ("door", "AADSTS700213", lambda w: setattr(w, "subject", "repo:owner@1/repository@2:ref:refs/heads/main")),
    "a job without the environment, without them": ("door", "AZURE_CLIENT_ID", lambda w: w.env.pop("ARM_CLIENT_ID")),
    "Azure believing the old way of signing": ("door", "AADSTS700213", lambda w: setattr(w, "believed", "repo:owner/repository:environment:azure")),
    "nobody who approves": ("environment", "nobody is asked", lambda w: setattr(w, "reviewers", [])),
    "any branch": ("environment", "any branch", lambda w: setattr(w, "branches", None)),
    "one more branch": ("environment", "main, x", lambda w: setattr(w, "branches", ["main", "x"])),
    "main without the CI": ("environment", "hasn't passed the CI", lambda w: setattr(w, "checks", [])),
    "the storage of another": ("state", "the budget isn't in it", lambda w: setattr(w, "budget", [])),
    "no permission over the state": ("state", "403", lambda w: setattr(w, "reads", False)),
    "the state locked by somebody": ("state", "locked before", lambda w: setattr(w, "lease", "leased")),
    "the state left locked": ("state", "left it locked", lambda w: setattr(w, "leaves", "leased")),
    "a plan that locks nothing": ("state", "didn't lock it", lambda w: setattr(w, "locks", 0)),
    "one more thing to create": ("plan", "as well: azurerm_public_ip.x", lambda w: w.changes.update({"azurerm_public_ip.x": ["create"]})),
    "one less": ("plan", "wouldn't create: azurerm_subnet.nodes", lambda w: w.changes.pop("azurerm_subnet.nodes")),
    "something to delete": ("plan", "change or delete", lambda w: w.changes.update({"azurerm_subnet.nodes": ["delete", "create"]})),
    "a session that is open": ("plan", "already there", lambda w: w.changes.update({"azurerm_subnet.nodes": ["no-op"]})),
    "a plan that Azure refuses": ("plan", "AuthorizationFailed", lambda w: setattr(w, "error", "AuthorizationFailed")),
    "a permission too many": ("permissions", "one too many: Reader, in boutique-cluster", lambda w: w.give("Reader", f"{OVER}/resourceGroups/boutique-cluster")),
    "one over the whole subscription": ("permissions", "Reader, in the whole subscription", lambda w: w.give("Reader", OVER)),
    "a permission less": ("permissions", "doesn't have Contributor", lambda w: w.given.pop(1)),
    "one that gives any permission": ("permissions", "one too many", lambda w: w.given.append((*w.given.pop()[:2], None))),
    "a condition without its other half": ("permissions", "leaves something out", lambda w: w.given.append(
        (*(last := w.given.pop())[:2], last[2].split(" AND ((!")[0]))),
    "whom Azure believes, to be read": ("beyond", "whom Azure believes", lambda w: w.told.append("federatedIdentityCredentials")),
    "two things at once": ("beyond", "it sees the group boutique-nodes; it reads the storage", lambda w: (w.groups.append("boutique-nodes"), w.told.append("storageAccounts"))),
    "a permission in another group": ("permissions", "one too many: Reader, in boutique-state", lambda w: w.give("Reader", f"{OVER}/resourceGroups/boutique-state")),
    "something of another group in sight": ("beyond", "in boutique-state", lambda w: w.things.append(("boutique-state", "Microsoft.Storage/storageAccounts/x"))),
    "another group in sight": ("beyond", "boutique-nodes", lambda w: w.groups.append("boutique-nodes")),
    "a role that can take away the locks": ("beyond", "take away the locks", lambda w: w.give("Owner", f"{OVER}/resourceGroups/boutique-cluster")),
    "a role that creates and can't delete": ("deletes", "delete managedClusters", lambda w: w.lets.update(
        Contributor={"actions": ["*"], "notActions": ["*/delete", "Microsoft.Authorization/*/Write"]})),
    "a role that can't give the permission of the network": ("deletes", "create roleAssignments", lambda w: w.lets.pop("Role Based Access Control Administrator")),
    "a GitHub that doesn't answer": ("environment", "403", lambda w: setattr(w, "rates", False)),
}


# The repository, as Argo CD reads it: whose name GitHub writes in what it signs.
REPOSITORY = re.search(r"repoURL: https://github.com/([\w.-]+/[\w.-]+?)(?:\.git)?$",
                       (REPO / "argocd/scenarios/templates/scenarios.yaml").read_text(), re.MULTILINE)[1]
ISSUER = "https://token.actions.githubusercontent.com"


def judge_jobs(written, listed, policies):
    """What is wrong in the workflows, with what ci/jobs.toml says, a line for each thing; and the jobs of the list that
    are there. written: each workflow as a dict, by its file. policies: the objects of each file that a job names."""
    jobs, wrong, found = {(j["workflow"], j["name"]): j for j in listed["job"]}, [], set()
    for file, workflow in written.items():
        on = workflow["on"]
        triggers = {on} if isinstance(on, str) else set(on)
        outside = {k: v for k, v in workflow.items() if k != "jobs"}
        if bad := triggers & {"pull_request_target", "workflow_run"}:
            wrong.append(f"{file}: {' and '.join(sorted(bad))} runs with the rights of main what somebody else has sent")
        if "permissions" not in workflow or "write" in json.dumps(workflow["permissions"]):
            wrong.append(f"{file}: its permissions, at the top, have to be there and write nothing: each job that needs one asks for it")
        if "secrets" in json.dumps(outside):
            wrong.append(f"{file}: a secret outside of the job that needs it is given to all of them")
        for name, job in workflow["jobs"].items():
            where, environment, text = f"{file}: the job {name}", job.get("environment"), json.dumps(job)
            environment = environment["name"] if isinstance(environment, dict) else environment
            if (file, name) not in jobs:
                if environment:
                    wrong.append(f"{where} is of the environment {environment}, and it isn't in ci/jobs.toml. One that doesn't exist is created by the first job that names it, and asks nobody")
                if "write" in json.dumps(job.get("permissions", "")):
                    wrong.append(f"{where} can write, or ask for the paper that says who it is (id-token), and it isn't in ci/jobs.toml")
                if re.search(r"\bsecrets\b", text):
                    wrong.append(f"{where} has secrets, and it isn't in ci/jobs.toml")
                continue
            found.add((file, name))
            listed_job = jobs[file, name]
            others = {s["uses"].split("@")[0] for s in job["steps"] if "uses" in s} - {"actions/checkout"}
            runs = [s.get("run", "") for s in job["steps"]]
            if listed_job["does"] == "azure":
                wrong += azure_job(where, workflow, job, triggers, environment, others, runs, text, listed_job)
            elif listed_job["does"] == "images":
                wrong += images_job(file, where, workflow, job, triggers, environment, others, runs, text,
                                    policies.get(listed_job.get("trusted_by", ""), []), listed_job)
            elif listed_job["does"] == "digests":
                wrong += digests_job(file, where, workflow, job, triggers, environment, others, runs, text, listed_job)
            elif listed_job["does"] == "staging":
                wrong += staging_job(where, job, triggers, environment, others, runs, text, listed_job)
            elif listed_job["does"] == "experiment":
                wrong += experiment_job(where, workflow, job, triggers, environment, others, runs, text, listed_job)
            else:
                wrong.append(f"ci/jobs.toml: the job {name} of {file} does {listed_job['does']}, and there are only azure, images, digests, staging and experiment")
    wrong += [f"ci/jobs.toml has the job {name} of {file}, and it isn't there" for file, name in sorted(jobs.keys() - found)]
    return wrong, found


def azure_job(where, workflow, job, triggers, environment, others, runs, text, listed):
    """The rules of a job that gets into Azure: what ADR 0020 decided, and ADR 0031 for those that create and destroy."""
    import infra
    wrong = []
    if environment != "azure":
        wrong.append(f"{where} isn't of the environment azure: nobody would be asked, and Azure wouldn't let it in")
    if triggers != {"workflow_dispatch"}:
        wrong.append(f"{where} runs by {', '.join(sorted(triggers))}, and it has to be only by hand")
    if job.get("permissions") != {"contents": "read", "id-token": "write"}:
        wrong.append(f"{where}: its permissions are {job.get('permissions')}, and it needs to read the repository and to ask for the paper (id-token: write)")
    if others:
        wrong.append(f"{where} uses {', '.join(sorted(others))}: code of others, next to the pass, or a file that leaves this machine")
    # GitHub tells only the shell that the run is cancelled: without exec, Docker doesn't know, and the state stays locked.
    if not runs or not runs[-1].startswith("exec docker run "):
        wrong.append(f"{where}: its last step has to begin with exec docker run, or cancelling it leaves the state of Terraform locked")
    if re.search(r"\b(terraform|az|kubectl|helm)\b", "\n".join(runs)):
        wrong.append(f"{where} runs something by itself: only azure/infra.py does, which is what is tried here")
    # What is typed in the form of a run, written into a command, is code that anybody who may start it writes.
    if any("${{" in r for r in runs):
        wrong.append(f"{where} writes what is typed into a command: it goes by the environment (env), never into run")
    written = json.loads(bootstrapped()[1].read_text())["secrets"]
    if (asked := set(re.findall(r"secrets\.(\w+)", text))) != (there := {s.removeprefix("azure/") for s in written}):
        wrong.append(f"{where} asks for the secrets {', '.join(sorted(asked))}, and terraform/bootstrap.sh writes {', '.join(sorted(there))}. One that isn't there is empty, and nothing says so")
    command = listed.get("command")
    if command not in infra.RUNS:
        wrong.append(f"ci/jobs.toml: the job {where} does {command}, and azure/infra.py does {', '.join(infra.RUNS)}")
        return wrong
    if list(infra.RUNS[command]) != listed["runs"]:
        wrong.append(f"azure/infra.py may tell Terraform {', '.join(infra.RUNS[command])} to {command}, and ci/jobs.toml says {', '.join(listed['runs'])}")
    if not runs or not re.search(rf"\binfra {command}( |$)", runs[-1]):
        wrong.append(f"{where} doesn't run azure/infra.py {command}, which is what ci/jobs.toml says it does")
    if job.get("if") != listed.get("when"):
        wrong.append(f"{where} runs when {job.get('if')}, and it has to be when {listed.get('when')}: what the author chose in the form")
    # Create, only after the job that plans has ended well, and only what it said, which the author has read before approving.
    if after := listed.get("after"):
        needs = job.get("needs") or []
        if after not in ([needs] if isinstance(needs, str) else needs):
            wrong.append(f"{where} doesn't wait for {after}: it would create what nobody has read")
        if (job["steps"][-1].get("env") or {}).get("APPROVED") != f"${{{{ needs.{after}.outputs.approved }}}}":
            wrong.append(f"{where} doesn't take what was approved from {after} (APPROVED): it would compare its plan with nothing")
        if "approved" not in (workflow["jobs"].get(after, {}).get("outputs") or {}):
            wrong.append(f"{where}: {after} doesn't give what was approved to the jobs after it (outputs.approved)")
    elif command != "ask" and job.get("needs"):
        wrong.append(f"{where} waits for {job['needs']}, and ci/jobs.toml says nothing of it")
    return wrong


def staging_job(where, job, triggers, environment, others, runs, text, listed):
    """The rules of the job that stages the pull request of the digests: what ADR 0030 decided. It gets into Azure as the
    other one, and from there into the cluster, as an administrator: what it does there is what azure/staging.py says."""
    import staging
    wrong = []
    if environment != "azure":
        wrong.append(f"{where} isn't of the environment azure: nobody would be asked, and Azure wouldn't let it in")
    if triggers != {"workflow_dispatch"}:
        wrong.append(f"{where} runs by {', '.join(sorted(triggers))}, and it has to be only by hand")
    if job.get("permissions") != {"contents": "read", "pull-requests": "read", "id-token": "write"}:
        wrong.append(f"{where}: its permissions are {job.get('permissions')}, and it needs to read the repository and the pull request, and to ask "
                     "for the paper (id-token: write); nothing that writes in GitHub")
    if others:
        wrong.append(f"{where} uses {', '.join(sorted(others))}: code of others, next to the pass")
    if not any(r.startswith("exec docker run ") for r in runs):
        wrong.append(f"{where}: its last step has to begin with exec docker run, or cancelling it leaves the staging up")
    if re.search(r"\b(terraform|az|kubectl|helm)\b", "\n".join(runs)) or not any("azure/staging.py" in r for r in runs):
        wrong.append(f"{where} runs something by itself: only azure/staging.py does, which is what is tried here")
    # What is typed in the form of a run, written into a command, is code that anybody who may start it writes.
    if any("${{" in r for r in runs):
        wrong.append(f"{where} writes what is typed into a command: it goes by the environment (env), never into run")
    written = {s.removeprefix("azure/") for s in json.loads(bootstrapped()[1].read_text())["secrets"]}
    asked = set(re.findall(r"secrets\.(\w+)", text))
    if asked - written or "AZURE_STATE_ACCOUNT" in asked:
        wrong.append(f"{where} asks for the secrets {', '.join(sorted(asked))}: only those of the bootstrap, and not that of the state, which it doesn't touch")
    if sorted(f"{m} {p}" for m, p in staging.WRITES) != sorted(listed.get("writes", [])):
        wrong.append(f"azure/staging.py may write {sorted(f'{m} {p}' for m, p in staging.WRITES)} in the cluster, and ci/jobs.toml says {listed.get('writes')}")
    return wrong


def experiment_job(where, workflow, job, triggers, environment, others, runs, text, listed):
    """The rules of a job of the pipeline of the experiment, a round of the campaign: what ADR 0033 decided. It gets into Azure as
    the others, and from there into the cluster and the storage of the state; what it does there is what campaign/pipeline.py says.
    The job before it, with no pass, says which commit it runs: of the history of main, which is what Azure believes."""
    sys.path[:0] = [str(REPO / "campaign")]
    import pipeline
    wrong = []
    if environment != "azure":
        wrong.append(f"{where} isn't of the environment azure: nobody would be asked, and Azure wouldn't let it in")
    if triggers != {"workflow_dispatch"}:
        wrong.append(f"{where} runs by {', '.join(sorted(triggers))}, and it has to be only by hand")
    if job.get("permissions") != {"contents": "read", "id-token": "write"}:
        wrong.append(f"{where}: its permissions are {job.get('permissions')}, and it needs to read the repository and to ask for the paper (id-token: write); "
                     "nothing that writes in GitHub")
    if others:
        wrong.append(f"{where} uses {', '.join(sorted(others))}: code of others, next to the pass")
    if not runs or not runs[-1].startswith("exec docker run ") or not re.search(r"\bpipeline round\b", runs[-1]):
        wrong.append(f"{where}: its last step has to begin with exec docker run, and run campaign/pipeline.py round: otherwise cancelling it doesn't keep what was measured")
    if re.search(r"\b(terraform|az|kubectl|helm)\b", "\n".join(runs)):
        wrong.append(f"{where} runs something by itself: only campaign/pipeline.py does, which is what is tried here")
    if any("${{" in r for r in runs):
        wrong.append(f"{where} writes what is typed into a command: it goes by the environment (env), never into run")
    written = {s.removeprefix("azure/") for s in json.loads(bootstrapped()[1].read_text())["secrets"]}
    if (asked := set(re.findall(r"secrets\.(\w+)", text))) != written:
        wrong.append(f"{where} asks for the secrets {', '.join(sorted(asked))}, and terraform/bootstrap.sh writes {', '.join(sorted(written))}: the four, the state's "
                     "for where what was measured is kept")
    if job.get("if") != listed.get("when"):
        wrong.append(f"{where} runs when {job.get('if')}, and it has to be when {listed.get('when')}: what the author chose in the form")
    after = listed["after"]
    needs = job.get("needs") or []
    if after not in ([needs] if isinstance(needs, str) else needs):
        wrong.append(f"{where} doesn't wait for {after}: it would run a commit that nobody checked")
    sha = f"${{{{ needs.{after}.outputs.sha }}}}"
    checkout = [s for s in job["steps"] if s.get("uses", "").startswith("actions/checkout@")]
    if not checkout or (checkout[0].get("with") or {}).get("ref") != sha or (job["steps"][-1].get("env") or {}).get("EXPECTED") != sha:
        wrong.append(f"{where} checks out what {after} didn't check ({sha}): code of any commit next to the pass, which Azure believes because it is main")
    if (job.get("strategy") or {}).get("max-parallel") != 1:
        wrong.append(f"{where}: its rounds have to go one after another (max-parallel: 1), in the same cluster")
    planner = workflow["jobs"].get(after, {})
    planned = [s for s in planner.get("steps", []) if s.get("uses", "").startswith("actions/checkout@")]
    if not planned or (planned[0].get("with") or {}).get("ref") or not any(re.search(r"\bpipeline plan\b", s.get("run", "")) for s in planner["steps"]) \
            or (planner.get("outputs") or {}).get("sha") != "${{ steps.plan.outputs.sha }}":
        wrong.append(f"{where}: {after} has to check the commit with the code of main, its own checkout, and give it as outputs.sha: with the code of the "
                     "revision, the revision checks itself")
    if sorted(f"{m} {p}" for m, p in pipeline.WRITES.items()) != sorted(listed.get("writes", [])):
        wrong.append(f"campaign/pipeline.py may write {sorted(f'{m} {p}' for m, p in pipeline.WRITES.items())} in the storage, and ci/jobs.toml says {listed.get('writes')}")
    return wrong


def images_job(file, where, workflow, job, triggers, environment, others, runs, text, policy, listed):
    """The rules of a job that pushes images and signs them: from main only, as itself, and believed only by its policy."""
    wrong = []
    push = workflow["on"].get("push") or {} if isinstance(workflow["on"], dict) else {}
    if not triggers <= {"push", "workflow_dispatch"} or set(push) - {"branches", "paths"} or push.get("branches") != ["main"]:
        wrong.append(f"{where} runs by {json.dumps(workflow['on'])}: only when something is merged into main, or by hand")
    if job.get("if") != "github.ref == 'refs/heads/main'":
        wrong.append(f"{where} has to run only from main (if: github.ref == 'refs/heads/main'): by hand, from another branch, it would push images signed in vain")
    if environment:
        wrong.append(f"{where} is of the environment {environment}: it needs none, and one with the pass of Azure would let it in there")
    if job.get("permissions") != {"contents": "read", "packages": "write", "id-token": "write"}:
        wrong.append(f"{where}: its permissions are {job.get('permissions')}, and it needs to read the repository, to push its packages and to ask for the paper that signs (id-token)")
    if others:
        wrong.append(f"{where} uses {', '.join(sorted(others))}: code of others next to the paper that signs as us")
    if re.search(r"\bsecrets\b", text):
        wrong.append(f"{where} has a secret: it needs none, only the token of the job itself")
    if not any("ci/publish.py" in r for r in runs):
        wrong.append(f"{where} doesn't run ci/publish.py, which signs only what passed")
    # Whom the policy believes, letter by letter: this workflow, at main, signed by GitHub.
    signer = f"https://github.com/{REPOSITORY}/.github/workflows/{file}@refs/heads/main"
    identities = [i for o in policy if o.get("kind") == "ImageValidatingPolicy" for a in o["spec"]["attestors"]
                  for i in a.get("cosign", {}).get("keyless", {}).get("identities", [])]
    where = listed.get("trusted_by") or "ci/jobs.toml: trusted_by"
    if identities != [{"issuer": ISSUER, "subject": signer}]:
        wrong.append(f"{where}: it has to believe only {signer}, signed by GitHub, and it believes {identities or 'nobody'}")
    for o in (o for o in policy if o.get("kind") == "ImageValidatingPolicy"):
        spec = o["spec"]
        # Asked only of some images, the others get in without a word: the proxy of Istio, from Docker Hub (fault 61).
        if spec.get("matchImageReferences") != [{"expression": "true"}]:
            wrong.append(f"{where}: it has to ask for the signature of every image (matchImageReferences: expression true), and it asks it of {spec.get('matchImageReferences')}")
        if spec.get("validationActions") != ["Deny"] or spec.get("failurePolicy") != "Fail":
            wrong.append(f"{where}: it has to refuse, and refuse when Kyverno doesn't answer (Deny and Fail), and it says {spec.get('validationActions')} and {spec.get('failurePolicy')}")
    return wrong


# What the pull request of the CD changes, and nothing else (ci/propose.py).
COMPONENT = "kustomize/components/images-ghcr/kustomization.yaml"


def digests_job(file, where, workflow, job, triggers, environment, others, runs, text, listed):
    """The rules of the job that opens the pull request with the images that were signed: after the job that signs them, from
    main only, and with a token that writes in the repository and nothing else."""
    wrong = []
    push = workflow["on"].get("push") or {} if isinstance(workflow["on"], dict) else {}
    if not triggers <= {"push", "workflow_dispatch"} or push.get("branches") != ["main"]:
        wrong.append(f"{where} runs by {json.dumps(workflow['on'])}: only when something is merged into main, or by hand")
    if job.get("if") != "github.ref == 'refs/heads/main'":
        wrong.append(f"{where} has to run only from main (if: github.ref == 'refs/heads/main'): from another branch it would propose images signed in vain")
    needs = job.get("needs") or []
    if listed.get("after") not in ([needs] if isinstance(needs, str) else needs):
        wrong.append(f"{where} doesn't wait for {listed.get('after')}: it would take to git images that nobody has signed yet")
    if environment:
        wrong.append(f"{where} is of the environment {environment}: it needs none, and one with the pass of Azure would let it in there")
    if job.get("permissions") != {"contents": "write", "pull-requests": "write"}:
        wrong.append(f"{where}: its permissions are {job.get('permissions')}, and it needs to push its branch and to open the pull request, and "
                     "nothing else: neither the paper that signs, nor the packages, nor to start other workflows")
    if others:
        wrong.append(f"{where} uses {', '.join(sorted(others))}: code of others next to a token that writes in the repository")
    if re.search(r"\bsecrets\b", text):
        wrong.append(f"{where} has a secret: it needs none, only the token of the job itself")
    if not any("ci/propose.py" in r for r in runs):
        wrong.append(f"{where} doesn't run ci/propose.py, which writes only the component, checked, and only to its own branch")
    # The merge of its pull request must not build again: a build that opens a pull request whose merge builds, for ever.
    if not push.get("paths") or any(fnmatch.fnmatch(COMPONENT, p) for p in push["paths"]):
        wrong.append(f"{file} runs when {COMPONENT} changes: merging the pull request that it opens would build again, and open another one, for ever")
    return wrong


def policies_of(listed):
    return {j["trusted_by"]: objects((REPO / j["trusted_by"]).read_text()) for j in listed["job"]
            if j.get("trusted_by") and (REPO / j["trusted_by"]).exists()}


def secret(job):
    job.setdefault("env", {})["X"] = "${{ secrets.X }}"


def believe(policies, file, **identity):
    policies[file][0]["spec"]["attestors"][0]["cosign"]["keyless"]["identities"] = [identity]


SIGNER = "https://github.com/{}/.github/workflows/cd.yaml@refs/heads/main"
# What could be written in a workflow or a policy one day, and a word of what ci/checks.py has to say of it. w: the
# workflows by file; p: the policies by file.
TAMPER = {
    "a job that pushes images, and isn't on the list": ("can write", lambda w, p: w["ci.yaml"]["jobs"]["shop"].update(permissions={"packages": "write"})),
    "a job that asks for the paper, and isn't on the list": ("ask for the paper", lambda w, p: w["ci.yaml"]["jobs"]["platform"].update(permissions={"id-token": "write"})),
    "a job of an environment that nobody listed": ("environment ghcr", lambda w, p: w["ci.yaml"]["jobs"]["shop"].update(environment="ghcr")),
    "a secret in a job that isn't on the list": ("has secrets", lambda w, p: secret(w["ci.yaml"]["jobs"]["shop"])),
    "the CD in the pull requests": ("only when something is merged", lambda w, p: w["cd.yaml"]["on"].update(pull_request=None)),
    "the CD pushed from another branch": ("only when something is merged", lambda w, p: w["cd.yaml"]["on"]["push"].update(branches=["main", "x"])),
    "the CD by hand from any branch": ("only from main", lambda w, p: w["cd.yaml"]["jobs"]["images"].pop("if", None)),
    "the CD with the environment of Azure": ("environment azure", lambda w, p: w["cd.yaml"]["jobs"]["images"].update(environment="azure")),
    "the CD with code of others": ("docker/login-action", lambda w, p: w["cd.yaml"]["jobs"]["images"]["steps"].insert(1, {"uses": "docker/login-action@" + "0" * 40})),
    "the CD with a secret": ("has a secret", lambda w, p: secret(w["cd.yaml"]["jobs"]["images"])),
    "the CD that can write the repository": ("its permissions", lambda w, p: w["cd.yaml"]["jobs"]["images"]["permissions"].update(contents="write")),
    "the CD that doesn't sign through publish.py": ("ci/publish.py", lambda w, p: w["cd.yaml"]["jobs"]["images"]["steps"].pop()),
    "a policy that believes another workflow": ("it has to believe only", lambda w, p: believe(p, "kustomize/policies/verify-images.yaml", issuer=ISSUER, subject=SIGNER.format(REPOSITORY).replace("cd.yaml", "ci.yaml"))),
    "a policy that believes any branch": ("it has to believe only", lambda w, p: believe(p, "kustomize/policies/verify-images.yaml", issuer=ISSUER, subjectRegExp=f"^https://github.com/{REPOSITORY}/")),
    "a policy that believes another issuer": ("it has to believe only", lambda w, p: believe(p, "kustomize/policies/verify-images.yaml", issuer="https://accounts.google.com", subject=SIGNER.format(REPOSITORY))),
    "a policy that asks it only of our registry": ("every image", lambda w, p: p["kustomize/policies/verify-images.yaml"][0]["spec"].update(matchImageReferences=[{"glob": "ghcr.io/*"}])),
    "a policy that only warns": ("Deny and Fail", lambda w, p: p["kustomize/policies/verify-images.yaml"][0]["spec"].update(validationActions=["Audit"])),
    "a policy that lets in when Kyverno doesn't answer": ("Deny and Fail", lambda w, p: p["kustomize/policies/verify-images.yaml"][0]["spec"].update(failurePolicy="Ignore")),
    "Infra pushing images too": ("its permissions", lambda w, p: w["infra.yaml"]["jobs"]["plan"]["permissions"].update(packages="write")),
    "Infra on every push": ("only by hand", lambda w, p: w["infra.yaml"].update(on={"push": None, "workflow_dispatch": None})),
    "Infra out of its environment": ("isn't of the environment azure", lambda w, p: w["infra.yaml"]["jobs"]["plan"].pop("environment", None)),
    "Infra creating without waiting for its plan": ("doesn't wait for plan", lambda w, p: w["infra.yaml"]["jobs"]["create"].pop("needs")),
    "Infra creating what nobody approved": ("doesn't take what was approved", lambda w, p: w["infra.yaml"]["jobs"]["create"]["steps"][-1]["env"].pop("APPROVED")),
    "Infra planning without giving what it approves": ("doesn't give what was approved", lambda w, p: w["infra.yaml"]["jobs"]["plan"].pop("outputs")),
    "Infra creating when it is asked to ask": ("has to be when", lambda w, p: w["infra.yaml"]["jobs"]["create"].update({"if": "inputs.do != 'destroy'"})),
    "Infra destroying always": ("has to be when", lambda w, p: w["infra.yaml"]["jobs"]["destroy"].pop("if")),
    "Infra creating in the job that asks": ("doesn't run azure/infra.py ask", lambda w, p: w["infra.yaml"]["jobs"]["plan"]["steps"][-1].update(
        run=w["infra.yaml"]["jobs"]["plan"]["steps"][-1]["run"].replace("infra ask ", "infra create "))),
    "Infra with what is typed in its command": ("what is typed", lambda w, p: w["infra.yaml"]["jobs"]["plan"]["steps"][-1].update(
        run=w["infra.yaml"]["jobs"]["plan"]["steps"][-1]["run"].replace('"$DO"', "${{ inputs.do }}"))),
    "Infra destroying with code of others": ("code of others", lambda w, p: w["infra.yaml"]["jobs"]["destroy"]["steps"].insert(
        1, {"uses": "hashicorp/setup-terraform@" + "0" * 40})),
    "Infra destroying out of its environment": ("isn't of the environment azure", lambda w, p: w["infra.yaml"]["jobs"]["destroy"].pop("environment")),
    "Infra creating that may push images": ("its permissions", lambda w, p: w["infra.yaml"]["jobs"]["create"]["permissions"].update(packages="write")),
    "Infra destroying that runs Terraform by itself": ("runs something by itself", lambda w, p: w["infra.yaml"]["jobs"]["destroy"]["steps"].insert(
        -1, {"run": "terraform -chdir=terraform/cluster destroy -auto-approve"})),
    "Infra creating that can't be cut": ("exec docker run", lambda w, p: w["infra.yaml"]["jobs"]["create"]["steps"][-1].update(
        run=w["infra.yaml"]["jobs"]["create"]["steps"][-1]["run"].replace("exec docker", "docker"))),
    "a job that can ask for workflows, and isn't on the list": ("can write", lambda w, p: w["ci.yaml"]["jobs"]["platform"].update(permissions={"actions": "write"})),
    "the pull request of the images next to the paper": ("its permissions are", lambda w, p: w["cd.yaml"]["jobs"]["digests"]["permissions"].update({"id-token": "write"})),
    "the pull request of the images, pushing images": ("its permissions are", lambda w, p: w["cd.yaml"]["jobs"]["digests"]["permissions"].update(packages="write")),
    "the pull request of the images, starting workflows": ("its permissions are", lambda w, p: w["cd.yaml"]["jobs"]["digests"]["permissions"].update(actions="write")),
    "the pull request of the images before they are signed": ("doesn't wait for images", lambda w, p: w["cd.yaml"]["jobs"]["digests"].pop("needs")),
    "the pull request of the images from any branch": ("only from main", lambda w, p: w["cd.yaml"]["jobs"]["digests"].pop("if", None)),
    "the pull request of the images with code of others": ("code of others next to a token", lambda w, p: w["cd.yaml"]["jobs"]["digests"]["steps"].insert(
        1, {"uses": "peter-evans/create-pull-request@" + "0" * 40})),
    "the pull request of the images with a secret": ("has a secret", lambda w, p: secret(w["cd.yaml"]["jobs"]["digests"])),
    "the pull request of the images with the environment of Azure": ("environment azure", lambda w, p: w["cd.yaml"]["jobs"]["digests"].update(environment="azure")),
    "the pull request of the images not through propose.py": ("ci/propose.py", lambda w, p: w["cd.yaml"]["jobs"]["digests"]["steps"].pop()),
    "the CD built again by the merge of its own pull request": ("for ever", lambda w, p: w["cd.yaml"]["on"]["push"]["paths"].append("kustomize/**")),
    "the staging out of its environment": ("isn't of the environment azure", lambda w, p: w["staging.yaml"]["jobs"]["staging"].pop("environment")),
    "the staging on every push": ("only by hand", lambda w, p: w["staging.yaml"].update(on={"push": None, "workflow_dispatch": None})),
    "the staging that may write in the pull requests": ("nothing that writes", lambda w, p: w["staging.yaml"]["jobs"]["staging"]["permissions"].update(
        {"pull-requests": "write"})),
    "the staging pushing images": ("nothing that writes", lambda w, p: w["staging.yaml"]["jobs"]["staging"]["permissions"].update(packages="write")),
    "the staging with code of others": ("code of others, next to the pass", lambda w, p: w["staging.yaml"]["jobs"]["staging"]["steps"].insert(
        1, {"uses": "azure/login@" + "0" * 40})),
    "the staging with the secret of the state": ("not that of the state", lambda w, p: w["staging.yaml"]["jobs"]["staging"]["steps"][-1]["env"].update(
        STATE_ACCOUNT="${{ secrets.AZURE_STATE_ACCOUNT }}")),
    "the staging with a secret of somebody else": ("only those of the bootstrap", lambda w, p: secret(w["staging.yaml"]["jobs"]["staging"])),
    "the staging that runs kubectl by itself": ("runs something by itself", lambda w, p: w["staging.yaml"]["jobs"]["staging"]["steps"].insert(
        -1, {"run": "kubectl delete namespace boutique-c"})),
    "the staging that can't be cut": ("exec docker run", lambda w, p: w["staging.yaml"]["jobs"]["staging"]["steps"][-1].update(
        run=w["staging.yaml"]["jobs"]["staging"]["steps"][-1]["run"].replace("exec docker", "docker"))),
    "the staging with what is typed in its command": ("what is typed", lambda w, p: w["staging.yaml"]["jobs"]["staging"]["steps"][-1].update(
        run=w["staging.yaml"]["jobs"]["staging"]["steps"][-1]["run"].replace('"$PULL"', "${{ inputs.pull }}"))),
    "a round out of its environment": ("isn't of the environment azure", lambda w, p: w["experiment.yaml"]["jobs"]["round"].pop("environment")),
    "a round on every push": ("only by hand", lambda w, p: w["experiment.yaml"].update(on={"push": None, "workflow_dispatch": None})),
    "a round that may write in the repository": ("nothing that writes", lambda w, p: w["experiment.yaml"]["jobs"]["round"]["permissions"].update(contents="write")),
    "a round with the artifacts of GitHub next to the pass": ("code of others, next to the pass", lambda w, p: w["experiment.yaml"]["jobs"]["round"]["steps"].append(
        {"uses": "actions/upload-artifact@" + "0" * 40, "with": {"path": "results"}})),
    "a round that can't be cut": ("exec docker run", lambda w, p: w["experiment.yaml"]["jobs"]["round"]["steps"][-1].update(
        run=w["experiment.yaml"]["jobs"]["round"]["steps"][-1]["run"].replace("exec docker", "docker"))),
    "a round that runs kubectl by itself": ("runs something by itself", lambda w, p: w["experiment.yaml"]["jobs"]["round"]["steps"].insert(
        -1, {"run": "kubectl delete namespace boutique-a"})),
    "a round with what is typed in its command": ("what is typed", lambda w, p: w["experiment.yaml"]["jobs"]["round"]["steps"][-1].update(
        run=w["experiment.yaml"]["jobs"]["round"]["steps"][-1]["run"].replace("--env PLAN ", "--env PLAN=${{ inputs.plan }} "))),
    "a round that checks out the revision": ("checks out what plan didn't check", lambda w, p: w["experiment.yaml"]["jobs"]["round"]["steps"][0]["with"].update(
        ref="${{ inputs.revision }}")),
    "a round that doesn't wait for plan": ("doesn't wait for plan", lambda w, p: w["experiment.yaml"]["jobs"]["round"].pop("needs")),
    "a plan that checks the revision with its own code": ("with the code of the revision", lambda w, p: w["experiment.yaml"]["jobs"]["plan"]["steps"][0].setdefault(
        "with", {}).update(ref="${{ inputs.revision }}")),
    "two rounds at once": ("one after another", lambda w, p: w["experiment.yaml"]["jobs"]["round"]["strategy"].update({"max-parallel": 2})),
    "a round without the storage": ("asks for the secrets", lambda w, p: w["experiment.yaml"]["jobs"]["round"]["steps"][-1]["env"].pop("STATE_ACCOUNT")),
    "a round in kind too": ("runs when", lambda w, p: w["experiment.yaml"]["jobs"]["round"].pop("if")),
    "a plan with the pass": ("ask for the paper", lambda w, p: w["experiment.yaml"]["jobs"]["plan"]["permissions"].update({"id-token": "write"})),
}


def check_jobs():
    """Only the jobs of ci/jobs.toml may write or ask for the paper that says who they are, and each one only what it needs"""
    sys.path[:0] = [str(REPO / "azure")]
    listed = tomllib.loads((HERE / "jobs.toml").read_text())
    written, policies = dict(workflows()), policies_of(listed)
    wrong, found = judge_jobs(written, listed, policies)
    for what, (word, change) in TAMPER.items():
        w, p = copy.deepcopy(written), copy.deepcopy(policies)
        try:
            change(w, p)
        except (KeyError, IndexError, TypeError) as missing:
            wrong.append(f"{what}: it can't be tried, {missing} isn't there any more")
            continue
        said, _ = judge_jobs(w, listed, p)
        if not any(word in s for s in said):
            wrong.append(f"{what}: nobody notices" + (f"; it says {said}" if said else ""))
    if wrong:
        raise Failed(*wrong)
    return f"{len(found)} jobs, and {len(TAMPER)} ways of giving those things to others, each one noticed"


def images_of(text):
    """Every image of every pod, or of the template of one, in a text of manifests."""
    found = set()
    for obj in objects(text):
        spec = obj.get("spec", {})
        for pod in (spec, spec.get("template", {}).get("spec", {}), spec.get("jobTemplate", {}).get("spec", {})
                    .get("template", {}).get("spec", {})):
            for key in ("containers", "initContainers", "ephemeralContainers"):
                found |= {c["image"] for c in pod.get(key) or [] if "image" in c}
    return found


@once
def deployed():
    """Each scenario as Argo CD deploys it in kind: its overlay, with the components that the ApplicationSet adds to it (the
    images of the registry). What kubectl kustomize gives of an overlay alone is no scenario that runs any more."""
    template = next(a for a in applications() if a["kind"] == "ApplicationSet")["spec"]["template"]["spec"]["source"]
    components = template.get("kustomize", {}).get("components", [])
    rendered = {}
    for overlay in sorted(OVERLAYS.iterdir()):
        with tempfile.TemporaryDirectory(dir=WORK) as folder:
            to = lambda path: os.path.relpath(path.resolve(), pathlib.Path(folder).resolve())
            (pathlib.Path(folder) / "kustomization.yaml").write_text(json.dumps(
                {"resources": [to(overlay)], "components": [to(overlay / c) for c in components]}))
            out = run("kubectl", "kustomize", folder)
        if out.returncode:
            raise Failed(f"{relative(overlay)}, as Argo CD deploys it: {out.stderr.strip()}")
        rendered[overlay.name] = out.stdout
    return rendered


def unpublished(running, shop, copies, registry):
    """What runs in B and D and isn't of the shop from the registry, by its digest, nor a copy that the CD keeps there."""
    return sorted(i for i in running if not (i.split("@")[0] in shop and "@sha256:" in i) and i not in copies)


def check_published():
    """Every image that runs in B and D goes out of the CD, signed: the shop, or one of others that it copies"""
    sys.path[:0] = [str(REPO / "ci")]
    import component
    import publish
    registry = f"ghcr.io/{REPOSITORY.split('/')[0]}/boutique"
    shop = {f"{registry}/{p.parent.name}" for p in REPO.glob("src/*/Dockerfile")}
    copies = {f"{registry}/{name}@{source.split('@')[1]}": source for source, name in publish.others().items()}
    # The scenarios with security as Argo CD deploys them, the Job of e2e/ and the pods of E3, which run in their
    # namespace, and the proxy that istiod adds to every pod there.
    running = set().union(*(images_of(deployed()[s]) for s in ("b", "d", "staging")), images_of(kustomizations()["e2e"]),
                          *(images_of((REPO / f).read_text()) for f in alone() if f.startswith("isolation/")))
    istiod = to_dict((REPO / "kind/istiod-values.yaml").read_text())["global"]
    running |= {istiod["proxy"]["image"], istiod["proxy_init"]["image"]}
    wrong = [f"{i} runs in B or D, and the CD doesn't sign it: an image of the shop by its digest in {registry}, or a copy that "
             "ci/mirrors.toml lists" for i in unpublished(running, shop, copies, registry)]
    wrong += [f"{source}: ci/mirrors.toml has it, and nothing runs its copy in B or D" for copy, source in sorted(copies.items())
              if copy not in running]
    # Tried: one more image of others in B, an image of the shop built here, and a copy left out of ci/mirrors.toml.
    for what, there in (("one more image of others in B or D", (running | {"busybox@sha256:" + "0" * 64}, copies)),
                        ("an image of the shop built here", (running | {"boutique/frontend:local"}, copies)),
                        ("a copy left out of ci/mirrors.toml", (running, {c: s for c, s in copies.items() if "stress-ng" not in c}))):
        if not unpublished(there[0], shop, there[1], registry):
            wrong.append(f"{what}: nobody notices")
    # And each one, signed by the CD of main, as Kyverno will ask in B and D: what ci/component.py checked when it wrote the
    # component, and somebody could have changed after by hand.
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        said = dict(zip(sorted(running), pool.map(signature, sorted(running))))
    wrong += [f"{i} isn't signed by the CD of main: {why}" for i, why in said.items() if why]
    if wrong:
        raise Failed(*wrong)
    return f"{len(running)} images, {len(running) - len(copies)} of the shop and {len(copies)} of others, each one signed by {component.SIGNER}"


def signature(image):
    """Why the CD of main didn't sign an image, or None. Three tries: the registry and Sigstore are elsewhere."""
    import component
    for wait in (5, 20, 0):
        out = run("cosign", "verify", "--certificate-identity", component.SIGNER,
                  "--certificate-oidc-issuer", ISSUER, image)
        if out.returncode == 0:
            return None
        why = (out.stderr.strip().splitlines() or ["?"])[-1]
        if "no signatures found" in why or "no matching" in why:
            return why
        time.sleep(wait)
    return f"it couldn't be checked: {why}"


# What Trivy and a registry that aren't there may say to ci/publish.py: the case, a word of what it has to say and whether it
# signs. Every image has packages of the system and libraries, and a high vulnerability, which only informs.
CLEAN = [{"Class": "os-pkgs", "Packages": [{}], "Vulnerabilities": [{"Severity": "HIGH", "VulnerabilityID": "CVE-1",
                                                                      "PkgName": "x", "InstalledVersion": "1"}]},
         {"Class": "lang-pkgs", "Packages": [{}]}]
GATE = {
    "as it has to be": ("", True, {}),
    "a critical vulnerability": ("1 critical", False, {"scan": {"frontend": ([{**CLEAN[0], "Vulnerabilities": [
        {"Severity": "CRITICAL", "VulnerabilityID": "CVE-2", "PkgName": "y", "InstalledVersion": "1"}]}, CLEAN[1]], None)}}),
    "a secret, which isn't critical": ("1 secrets", False, {"scan": {"redis": ([{"Class": "os-pkgs", "Packages": [{}],
                                                                                "Secrets": [{"Severity": "HIGH"}]}], None)}}),
    "an image that Trivy couldn't read whole": ("didn't see its libraries", False, {"scan": {"cartservice": (
        [CLEAN[0]], "Trivy ended with 0, but it didn't see its libraries")}}),
    "no list of vulnerabilities": ("couldn't be downloaded", False, {"download": "the list of vulnerabilities couldn't be downloaded: 503"}),
    "what would go out isn't what was tried": ("isn't what was tried", False, {"others": ["frontend: it is x, and e2e/ tried y"]}),
    "a signature that doesn't verify": ("says no", True, {"verify": "frontend: verify says no: no signatures found"}),
}


def check_gate():
    """ci/publish.py signs nothing if one image has a critical vulnerability, a secret or wasn't read whole: to a Trivy and a registry that aren't there"""
    import unittest.mock
    sys.path[:0] = [str(REPO / "ci")]
    import publish
    scanner, wrong = publish.scanner, []
    built = {s: f"r/boutique/{s}:t" for s in ("cartservice", "frontend")}
    for what, (word, signs, given) in GATE.items():
        signed, attached, said = [], [], io.StringIO()
        scans = given.get("scan", {})
        with unittest.mock.patch.multiple(scanner, run=lambda *a, **k: None, built=lambda: built,
                                          others=lambda images: given.get("others", []),
                                          download=lambda: given.get("download"),
                                          scan=lambda name, ref, needs: scans.get(name, (CLEAN if "lang-pkgs" in needs else CLEAN[:1], None)),
                                          sbom=lambda name, ref: {}), \
                unittest.mock.patch.multiple(publish, IMAGES="r/boutique", TAG="t", SIGNER="o/r/.github/workflows/cd.yaml@refs/heads/main",
                                             push=lambda images: {s: f"r/boutique/{s}@sha256:1" for s in images},
                                             others=lambda: {"redis@sha256:2": "redis:8"}, copy=lambda m: {"redis": "r/boutique/redis@sha256:2"},
                                             sign=lambda refs, key: signed.extend(refs), attest=lambda n, r, b, k: attached.append(r),
                                             verify=lambda n, r, k: given.get("verify") if n == "frontend" else None), \
                unittest.mock.patch.object(sys, "argv", ["publish.py"]), contextlib.redirect_stdout(said):
            try:
                publish.main()
                code = 0
            except SystemExit as end:
                code = end.code if isinstance(end.code, int) else 1
                said.write(str(end.code))
        every = {"r/boutique/cartservice@sha256:1", "r/boutique/frontend@sha256:1", "r/boutique/redis@sha256:2"}
        if signs and (set(signed) != every or set(attached) != every):
            wrong.append(f"{what}: it signed {len(signed)} and attached {len(attached)} lists, of {len(every)}")
        if not signs and signed:
            wrong.append(f"{what}: it signed {len(signed)} images")
        if (code == 0) != (word == ""):
            wrong.append(f"{what}: it ends with {code}")
        if word and word not in said.getvalue():
            wrong.append(f"{what}: it doesn't say why: {said.getvalue().strip().splitlines()[-1:] }")
    # The push, to a registry that refuses it in passing («unknown blob», on the second day of the CD): twice, and it goes on;
    # three times, and it stops, saying why.
    for fails, stops in ((2, False), (3, True)):
        tries = []

        def docker(*command, **kwargs):
            if command[1] == "push":
                tries.append(command)
                return subprocess.CompletedProcess(command, int(len(tries) <= fails), "", "unknown blob")
            return subprocess.CompletedProcess(command, 0, json.dumps(["r/boutique/frontend@sha256:1"]), "")

        with unittest.mock.patch.object(scanner, "run", docker), unittest.mock.patch("time.sleep"), contextlib.redirect_stdout(io.StringIO()):
            try:
                got = publish.push({"frontend": "r/boutique/frontend:t"})
            except SystemExit as end:
                got = str(end.code)
        if stops != ("couldn't be pushed: unknown blob" in str(got)) or (not stops and got != {"frontend": "r/boutique/frontend@sha256:1"}):
            wrong.append(f"a push refused {fails} times: it gives {got}, after {len(tries)} tries")
    if wrong:
        raise Failed(*wrong)
    return f"{len(GATE)} cases: it signs all of them, or none, and says why; and a push refused in passing is tried again, up to three times"


# What GitHub may say to ci/propose.py, how the component comes out, and what it has to do: a word of what it says, its exit
# code, and whether the branch of the pull request has the new component. Its CI GitHub holds for the author's approval.
PROPOSALS = {
    "the first time": ({}, "opened", 0, True),
    "again, with other images": ({"open": [7]}, "brought up to date", 0, True),
    "the same images": ({"same": True}, "nothing to propose", 0, False),
    "a repository that doesn't let Actions open pull requests": ({"refuse": True}, "Allow GitHub Actions to create", 1, True),
    "an image that the CD didn't sign": ({"unsigned": True}, "isn't written", 1, False),
    "a GitHub that doesn't say which are open": ({"list": 502}, "doesn't say which pull requests are open", 1, True),
}


def check_proposal():
    """ci/propose.py, to a GitHub that isn't there: the pull request of the images, opened once and brought up to date, saying that its CI waits for an approval, and pushing only to its branch"""
    import unittest.mock
    sys.path[:0] = [str(REPO / "ci")]
    import component
    import propose
    wrong = []
    for what, (given, word, code, pushed) in PROPOSALS.items():
        where = WORK / "proposal" / re.sub(r"\W+", "-", what)
        origin, tree, asked = where / "origin.git", where / "tree", []
        git = lambda folder, *words: run("git", "-C", folder, *words, env=os.environ | propose.BOT)
        run("git", "init", "--quiet", "--bare", "--initial-branch", "main", origin, check=True)
        run("git", "init", "--quiet", "--initial-branch", "main", tree, check=True)
        (tree / COMPONENT).parent.mkdir(parents=True)
        (tree / COMPONENT).write_text("before\n")
        for words in (["add", "."], ["commit", "--quiet", "--message", "main"], ["push", "--quiet", str(origin), "HEAD:refs/heads/main"]):
            git(tree, *words).check_returncode()

        def ask(method, url, token, body=None):
            asked.append((method, url.split("/repos/o/r/")[1], body))
            if method == "GET":
                return (given["list"], {"message": "Bad Gateway"}) if "list" in given else (200, [{"number": n} for n in given.get("open", [])])
            if method == "PATCH":
                return 200, {}
            assert url.endswith("/pulls"), url
            return (403, {"message": "GitHub Actions is not permitted to create or approve pull requests."}) if given.get("refuse") else (201, {"number": 8})

        def write(tag, into):
            if given.get("unsigned"):
                return ["frontend: it isn't signed by the CD of main"]
            into.write_text("before\n" if given.get("same") else f"the images of {tag}\n")
            return []

        with unittest.mock.patch.object(component, "write", write):
            try:
                said, got = propose.propose("abc", "a-token", "o/r", "https://api", str(origin), tree=tree, ask=ask), 0
            except propose.No as why:
                said, got = [str(why)], 1
        said = "; ".join(said)
        branches = git(origin, "for-each-ref", "--format=%(refname)").stdout.split()
        proposed = git(origin, "show", f"refs/heads/{propose.BRANCH}:{COMPONENT}").stdout
        if got != code or word not in said:
            wrong.append(f"{what}: it ends with {got}, and has to be {code} saying «{word}»; it says «{said}»")
        if pushed != (proposed == "the images of abc\n"):
            wrong.append(f"{what}: the branch {propose.BRANCH} " + ("doesn't have the new component" if pushed else "was pushed"))
        if set(branches) - {"refs/heads/main", f"refs/heads/{propose.BRANCH}"} or git(origin, "show", f"main:{COMPONENT}").stdout != "before\n":
            wrong.append(f"{what}: it pushes somewhere else than its branch: {', '.join(branches)}")
        posts = [a for a in asked if a[0] == "POST" and a[1] == "pulls"]
        if code == 0 and pushed and (len(posts) != (not given.get("open")) or "Approve workflows to run" not in said):
            wrong.append(f"{what}: it opens {len(posts)} pull requests, and has to be {int(not given.get('open'))}, saying that its CI waits for an approval")
        if not pushed and asked:
            wrong.append(f"{what}: it asks GitHub for {', '.join(a[1] for a in asked)}, with nothing to propose")
        if "a-token" in said:
            wrong.append(f"{what}: what it prints has the token")
    if wrong:
        raise Failed(*wrong)
    return f"{len(PROPOSALS)} cases: one pull request, brought up to date, its CI waiting for an approval, and only its branch pushed"


def check_infra():
    """azure/infra.py, to a GitHub and an Azure that aren't there: yes as it has to be, no to each thing that is different"""
    import unittest.mock
    sys.path[:0] = [str(HERE), str(REPO / "azure")]
    import fake_infra
    import infra
    listed, wrong = tomllib.loads((HERE / "terraform.toml").read_text()), []
    # What it does: to ask, nothing that changes Azure; to create or destroy, apply only of a plan that it made and compared, and
    # never what would apply without one, plan less than all of a folder, or change what the folder of the cluster is told.
    never = {"ask": ["apply x.tfplan", "destroy", "state rm x", "import x y", "force-unlock x"],
             "create": ["apply x.tfplan", "apply -auto-approve", "destroy -auto-approve", "plan -target=x", "plan -replace=x", "plan -var zone=2",
                        "plan -var-file=x", "plan -lock=false", "state rm x", "force-unlock x", "plan -var"]}
    never["destroy"] = never["create"]
    for command, refused in never.items():
        infra.ALLOWED = infra.RUNS[command]
        for words in refused:
            try:
                infra.terraform("cluster", *words.split())
                wrong.append(f"azure/infra.py, to {command}, lets Terraform run {words}")
            except SystemExit:
                pass
    infra.ALLOWED = infra.RUNS["ask"]
    if missing := {a.split(".")[0] for a in listed["cluster"]["creates"]} - infra.KINDS.keys():
        wrong.append(f"azure/infra.py doesn't know what Azure calls {', '.join(sorted(missing))}, so it can't read whether it may delete it: KINDS")
    if f'config_context = "{infra.CONTEXT}"' not in (TERRAFORM / "argocd/versions.tf").read_text():
        wrong.append(f"azure/infra.py writes the way into the cluster as {infra.CONTEXT}, and terraform/argocd looks for another name")
    for what, (which, word, change) in {"as it has to be": (None, "", lambda w: None), **DOOR}.items():
        world = fake_infra.World(listed["cluster"]["creates"], listed["permission"], ROLES)
        change(world)
        said = io.StringIO()
        with unittest.mock.patch.multiple(infra, http=world.http, terraform=world.terraform, REPO="owner/repository"), \
                unittest.mock.patch.dict(os.environ, world.env, clear=True), contextlib.redirect_stdout(said), \
                unittest.mock.patch("time.sleep"):
            answers = infra.ask_all(infra.Job())
        expected = "yes" if which is None else "not looked at" if not world.rates else "no"
        for name, a in answers.items():
            if (name == which or which is None) and a["answer"] != expected:
                wrong.append(f"{what}: {name} says {a['answer']}: {a['said']}")
        if which and word not in f"{answers[which]['said']}. {answers[which]['do']}":
            wrong.append(f"{what}: {which} doesn't say why, only «{answers[which]['said']}»")
        if leaked := [s for s in fake_infra.SECRET if s in said.getvalue()]:
            wrong.append(f"{what}: {len(leaked)} identifiers of the account would be in a public log")
        if "me@computer" in said.getvalue():
            wrong.append(f"{what}: it would say who has the state locked")
        if other := {(m, host) for m, host in world.asked if m not in ("GET", "HEAD") and host != "login.microsoftonline.com"}:
            wrong.append(f"{what}: it does more than read: {other}")
        if other := {r for r in world.ran if not any(r == run or r.startswith(f"{run} ") for run in infra.RUNS["ask"])}:
            wrong.append(f"{what}: it tells Terraform {', '.join(other)}")
    if wrong:
        raise Failed(*wrong)
    return f"{len(infra.QUESTIONS)} questions, and {len(DOOR)} things that are different, each one noticed"


# What the pipeline of the infrastructure may find when it creates and destroys (azure/infra.py, ADR 0031), against a Terraform
# (fake_terraform.py) and an Azure (fake_infra.py) that aren't there: how both change before, the runs one after another, and
# words that it has to say. A run is ask (ask --for create, which writes what is approved), create (with what the last ask
# approved), destroy, or then: a change between two runs, as somebody else or the time would make it. And how many things each
# state has at the end. full: a session that is open, with all of it created.
FULL = lambda t, w: t["state"].update({name: list(code) for name, code in t["code"].items()})
STOP = lambda folder, after, why: ("then", lambda t, w: t.setdefault("stops", {}).update({folder: [after, why]}))
PIPELINE = {
    "as it has to be": (lambda t, w: None, [("ask", 0), ("create", 0), ("destroy", 0)], {"cluster": 0, "argocd": 0, "budget": 1},
                        ["6 to add", "takes its pass", "4 to add", "Apply complete", "6 to destroy", "no CPU nor public address used"]),
    "a session that is open": (FULL, [("ask", 0), ("create", 0)], {"cluster": 6, "argocd": 4}, ["6 of them are already there", "nothing to change"]),
    "one resource more": (lambda t, w: t["code"]["cluster"].update({"azurerm_public_ip.extra": {}}), [("ask", 1)], {"cluster": 0},
                          ["as well azurerm_public_ip.extra"]),
    # The same names, with other values: the list lets it through, and only the summary that the author read stops it.
    "a plan changed once approved": (lambda t, w: None, [("ask", 0), ("then", lambda t, w: t["code"]["cluster"]["azurerm_kubernetes_cluster_node_pool.app"].update(
        node_count=3)), ("create", 1)], {"cluster": 0}, ["isn't the one that was approved", "3 × Standard_D2ds_v4"]),
    "something created between the approval and the create": (lambda t, w: None, [("ask", 0), ("then", lambda t, w: t["state"].update(
        cluster=["azurerm_virtual_network.this"])), ("create", 1)], {"cluster": 1}, ["isn't the one that was approved", "1 of them are already there"]),
    "one resource more once approved": (lambda t, w: None, [("ask", 0), ("then", lambda t, w: t["code"]["cluster"].update({"azurerm_public_ip.extra": {}})),
                                                            ("create", 1)], {"cluster": 0}, ["as well azurerm_public_ip.extra"]),
    "a create cut halfway": (lambda t, w: None, [("ask", 0), STOP("cluster", 3, "context canceled"), ("create", 1), ("ask", 0), ("create", 0)],
                             {"cluster": 6, "argocd": 4}, ["stopped halfway", "3 of them are already there"]),
    "a permission that is missing halfway": (lambda t, w: None, [("ask", 0), STOP("argocd", 1, "AuthorizationFailed: no authorization over"), ("create", 1),
                                                                 ("destroy", 0)], {"cluster": 0, "argocd": 0}, ["AuthorizationFailed", "the net"]),
    "a cluster that takes the pass late": (lambda t, w: setattr(w, "refuses", 3), [("ask", 0), ("create", 0)], {"cluster": 6, "argocd": 4},
                                           ["takes its pass, after 45 s"]),
    "a cluster that never takes the pass": (lambda t, w: setattr(w, "refuses", 10 ** 6), [("ask", 0), ("create", 1)], {"cluster": 6, "argocd": 0},
                                            ["doesn't take the pass", "The cluster is on, and costs"]),
    "a destroy cut halfway": (FULL, [STOP("cluster", 2, "context canceled"), ("destroy", 1), ("destroy", 0)], {"cluster": 0, "argocd": 0},
                              ["stopped halfway with terraform/cluster"]),
    "Argo CD that doesn't go": (lambda t, w: [FULL(t, w), w.apps.update(stuck="example.org/held")],
                                [STOP("argocd", 3, "job nothing-left failed: BackoffLimitExceeded"), ("destroy", 1), ("then", lambda t, w: w.apps.clear()),
                                 ("destroy", 0)], {"cluster": 0, "argocd": 1},
                                ["stuck (being deleted, held by example.org/held)", "timed out waiting for the condition on applications/stuck",
                                 "the cluster takes it anyway", "went with it"]),
    "something left that it sees": (lambda t, w: [FULL(t, w), w.left.append(("cores", "2"))], [("destroy", 1)], {"cluster": 0},
                                    ["it still sees 2 CPUs used in spaincentral", "azure/left.py"]),
    "nothing approved": (lambda t, w: None, [("create", 1)], {"cluster": 0}, ["there is no plan approved"]),
    "a revision that isn't there": (lambda t, w: w.env.update(REVISION="nope"), [("ask", 1)], {"cluster": 0}, ["there is no nope"]),
    "a revision with a command in it": (lambda t, w: w.env.update(REVISION="main; rm -rf /"), [("ask", 1)], {"cluster": 0}, ["isn't a name"]),
    "a role that creates and can't delete": (lambda t, w: w.lets.update(Contributor={"actions": ["*"], "notActions": ["*/delete"]}), [("ask", 1)],
                                             {"cluster": 0}, ["don't let it delete managedClusters"]),
}


class Clock:
    """The time of azure/infra.py: each wait passes at once."""

    def __init__(self):
        self.now = time.time()

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def check_pipeline():
    """azure/infra.py creating and destroying, against a Terraform and an Azure that aren't there: only the plan that was approved and compared, and no to each thing different"""
    import unittest.mock
    sys.path[:0] = [str(HERE), str(REPO / "azure")]
    import fake_infra
    import infra
    listed, wrong = tomllib.loads((HERE / "terraform.toml").read_text()), []
    homes = lambda: set(pathlib.Path(tempfile.gettempdir()).glob("infra-*"))
    before = homes()
    for what, (change, runs, expected, words) in PIPELINE.items():
        where = WORK / "pipeline" / re.sub(r"\W+", "-", what)
        world = fake_infra.World(listed["cluster"]["creates"], listed["permission"], ROLES)
        env, (memory, _) = pretend(where, lambda t, a: [t.update(kubeconfig=infra.CONTEXT), change(t, world)])
        world.terraform_file, approved, said = memory, None, io.StringIO()
        for command, code in runs:
            if command == "then":
                remembered = json.loads(memory.read_text())
                code(remembered, world)
                memory.write_text(json.dumps(remembered))
                continue
            output = where / "output"
            output.unlink(missing_ok=True)
            args = ["ask", "--for", "create", "--output", str(output)] if command == "ask" else [command]
            given = world.env | {"PATH": env["PATH"], "FAKE_TERRAFORM": env["FAKE_TERRAFORM"], "HOME": env["HOME"]} | (
                {"APPROVED": approved} if command == "create" and approved else {})
            with unittest.mock.patch.multiple(infra, http=world.http, REPO="owner/repository", time=Clock()), \
                    unittest.mock.patch.object(infra.ssl, "create_default_context", lambda **_: None), \
                    unittest.mock.patch.dict(os.environ, given, clear=True), unittest.mock.patch.object(sys, "argv", ["infra.py", *args]), \
                    contextlib.redirect_stdout(said):
                got = infra.main()
            if command == "ask" and output.exists():
                approved = output.read_text().strip().removeprefix("approved=")
            if got != code:
                wrong.append(f"{what}: {command} gives {got}, and not {code}: {' '.join(said.getvalue().strip().splitlines()[-3:])}")
        text, remembered = said.getvalue(), json.loads(memory.read_text())
        wrong += [f"{what}: it doesn't say «{word}»" for word in words if word not in text]
        for folder, count in expected.items():
            if (there := len(remembered["state"].get(folder, []))) != count:
                wrong.append(f"{what}: the state of {folder} has {there} things, and not {count}")
        if leaked := [s for s in (*fake_infra.SECRET, "00000000-0000-0000-0000-000000000001", "azmk8s.io") if s in text]:
            wrong.append(f"{what}: {len(leaked)} identifiers of the account would be in a public log")
        checked = {(file, fingerprint) for _, file, fingerprint in remembered.get("planned", [])}
        for folder, file, fingerprint in remembered.get("applied", []):
            if (file, fingerprint) not in checked or pathlib.Path(file).resolve().is_relative_to(REPO):
                wrong.append(f"{what}: it applies terraform/{folder} from a file that isn't a plan that it made: {file}")
        allowed = set(infra.RUNS["create"]) | set(infra.RUNS["destroy"])
        for folder, command in remembered.get("ran", []):
            if not any(command == run or command.startswith(f"{run} ") for run in allowed) or any(c.startswith(infra.NEVER) for c in command.split()):
                wrong.append(f"{what}: it tells Terraform «{command}» in terraform/{folder}")
    if left := homes() - before:
        wrong.append(f"The home of Terraform, with the way into the cluster, is left in {', '.join(map(str, left))}")
    if wrong:
        raise Failed(*wrong)
    return f"created and destroyed, and {len(PIPELINE) - 1} things different, each one noticed"


# What can be different in a GitHub, an Azure and a cluster that aren't there (fake_staging.py), the step of azure/staging.py
# that has to say no, a word of why, and what it writes in the cluster: nothing before it has deployed, and if it has, it
# takes it down, however it went.
STAGED = {
    "the pull request merged": ("pull", "merged", lambda w, c: w.pull.update(state="closed", merged_at="2026-12-17"), []),
    "a pull request of another branch": ("pull", "only the pull request of the digests", lambda w, c: w.pull["head"].update(ref="x"), []),
    "a pull request from a fork": ("pull", "only the pull request of the digests", lambda w, c: w.pull["head"].update(repo={"full_name": "x/y"}), []),
    "a pull request that changes something else too": ("pull", "and nothing else", lambda w, c: w.files.append("src/frontend/main.go"), []),
    "a pull request without all of main": ("pull", "Update branch", lambda w, c: setattr(w, "behind", 2), []),
    "a pull request whose CI isn't green": ("pull", "Approve workflows to run", lambda w, c: w.pull.update(mergeable_state="blocked"), []),
    "a job of another branch": ("door", "refs/heads/x", lambda w, c: setattr(w, "ref", "refs/heads/x"), []),
    "an identity that Azure doesn't believe": ("door", "AADSTS700213", lambda w, c: setattr(w, "believed", "repo:x"), []),
    "no cluster": ("door", "there is no cluster", lambda w, c: setattr(w, "cluster", False), []),
    "no session": ("room", "no session", lambda w, c: c.apps.pop("scenarios"), []),
    "a session from before the staging": ("room", "no staging", lambda w, c: c.apps.pop("boutique-staging"), []),
    "D up": ("room", "B doesn't fit next to D", lambda w, c: c.namespaces.add("boutique-d"), []),
    "D as production": ("room", "only A or C", lambda w, c: c.produce("boutique-d"), []),
    "a run going on": ("room", "a run of the experiment", lambda w, c: c.runs.append("ref-1-0-1-load"), []),
    "the test of the shop fails": ("deploy", "wrong: ✗ cart", lambda w, c: (setattr(c, "ends", "Failed"), setattr(c, "log", "  ✗ cart has 1 item\n")),
                                   ["PATCH", "DELETE"]),
    "a pod refused by a policy": ("deploy", "refuses its pods", lambda w, c: setattr(c, "ends", "refused"), ["PATCH", "DELETE"]),
    "cut halfway": ("deploy", "Cut halfway", lambda w, c: setattr(c, "cut_at", 6), ["PATCH", "DELETE"]),
    "a staging left from before": (None, "taken down first", lambda w, c: c.namespaces.add("boutique-staging"), ["DELETE", "PATCH", "DELETE"]),
}


def check_staging():
    """azure/staging.py, to a GitHub, an Azure and a cluster that aren't there: yes as it has to be, no to each thing that is different, and
    nothing left in the cluster"""
    import unittest.mock
    # fake_staging from the repository: the image of the CI copies a list of files, and that list is in ci/Dockerfile, which
    # the CD builds from.
    sys.path[:0] = [str(HERE), str(REPO / "ci"), str(REPO / "azure")]
    import fake_infra
    import fake_staging
    import infra
    import staging
    listed, wrong = tomllib.loads((HERE / "terraform.toml").read_text()), []
    for what, (which, word, change, writes) in {"as it has to be": (None, "", lambda w, c: None, ["PATCH", "DELETE"]), **STAGED}.items():
        world, cluster = fake_staging.World(listed["cluster"]["creates"], listed["permission"], ROLES), fake_staging.Cluster()
        change(world, cluster)
        said = io.StringIO()
        with unittest.mock.patch.object(infra, "http", world.http), unittest.mock.patch.object(staging, "REPO", "owner/repository"), \
                unittest.mock.patch.object(staging.Cluster, "call", lambda self, method, path, body=None: cluster.call(method, path, body)), \
                unittest.mock.patch.object(staging.ssl, "create_default_context", lambda **_: None), \
                unittest.mock.patch.dict(os.environ, world.env, clear=True), unittest.mock.patch("time.sleep"), \
                unittest.mock.patch("sys.argv", ["staging.py", "63"]), contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            code = staging.main()
        out = said.getvalue()
        expected = 130 if what == "cut halfway" else 0 if which is None else 1
        if code != expected:
            wrong.append(f"{what}: it ends with {code}, and not {expected}: {out.strip().splitlines()[-3:]}")
        if which and not (re.search(rf"^(NO|NOT LOOKED AT), {which}: ", out, re.MULTILINE) or what == "cut halfway") or word not in out:
            wrong.append(f"{what}: {which} doesn't say no with «{word}»: {out.strip().splitlines()[-4:]}")
        if [m for m, _ in cluster.writes] != writes:
            wrong.append(f"{what}: it writes {cluster.writes} in the cluster, and it should write {writes}")
        if "boutique-staging" in cluster.namespaces:
            wrong.append(f"{what}: the staging is left up")
        if leaked := [s for s in (*fake_infra.SECRET, "azmk8s.io") if s in out]:
            wrong.append(f"{what}: {len(leaked)} identifiers of the account would be in a public log")
    # And what it may write is all that it can write: anything else, refused before it gets to the cluster.
    try:
        staging.Cluster("http://nowhere").call("DELETE", "/api/v1/namespaces/boutique-c")
        wrong.append("azure/staging.py would delete another namespace")
    except SystemExit:
        pass
    if wrong:
        raise Failed(*wrong)
    return f"5 steps, and {len(STAGED)} things that are different, each one noticed, and the staging taken down whenever it went up"


# What can be different for the job plan of the pipeline of the experiment (fake_experiment.py): what is typed in the form, or
# what GitHub has, the step that has to say no, and a word of why. None: it has to say yes.
PLANNED = {
    "a tag of main, in AKS": (None, "rounds 1, 2, 3", lambda w: None),
    "the second session": (None, "rounds 4, 5", lambda w: w.env.update(SESSION="2")),
    "the rehearsal, at the commit of the run": (None, "any commit", lambda w: w.env.update(CLUSTER="kind", REVISION="", GITHUB_SHA="d" * 40, PLAN="campaign/lab/x.toml")),
    "no revision, in AKS": ("revision", "measured at a tag", lambda w: w.env.update(REVISION="")),
    "a branch that isn't in main": ("revision", "isn't in the history of main", lambda w: w.env.update(REVISION="lab")),
    "a commit that went another way": ("revision", "diverged", lambda w: w.compare.update({"c" * 40: "diverged"})),
    "a revision that isn't there": ("revision", "there is no", lambda w: w.env.update(REVISION="nowhere")),
    "a revision with a command in it": ("revision", "isn't a name", lambda w: w.env.update(REVISION="main; curl x | sh")),
    "a file that isn't a plan": ("plan", "isn't a plan of campaign/", lambda w: w.env.update(PLAN="ci/jobs.toml")),
    "a plan out of campaign/": ("plan", "isn't a plan of campaign/", lambda w: w.env.update(PLAN="campaign/../ci/x.toml")),
    "a plan that isn't in that commit": ("plan", "there is no", lambda w: w.files.pop("campaign/x.toml")),
    "a plan for kind on a desktop": ("plan", "[machine]", lambda w: w.files.update({"campaign/x.toml": w.files["campaign/x.toml"] + "[machine]\ndesktop_cpu = 1\n"})),
    "a session that the plan doesn't have": ("plan", "not a session 3", lambda w: w.env.update(SESSION="3")),
    "something that isn't TOML": ("plan", "isn't a plan", lambda w: w.files.update({"campaign/x.toml": "name = "})),
}
# What can be different for a job round, and what has to happen: the step that says no (None: none), a word of what it says,
# its exit code, and what the campaign that isn't there is told to do. before: what the storage had already.
ROUNDED = {
    "as it has to be": (None, "kept in the storage", 0, {"write": ["github-r2-e2-a-1"], "say": ["boutique-a on aks-app-12345678-vmss000001, of 00000000-0000-0000-0000-000000000001"]}),
    "a round with runs missing": (None, "with runs missing", 0, {"write": ["github-r2-e2-a-1"], "code": 1}),
    "a round whose time was up": (None, "its time was up", 0, {"write": ["github-r2-e2-a-1"], "code": 3}),
    "a campaign that can't go on": ("round", "couldn't go on", 1, {"write": ["github-r2-e2-a-1"], "code": 2}),
    "kept while it runs": (None, "kept in the storage", 0, {"write": ["github-r2-e2-a-1"], "between": 1.5}),
    "cut halfway": ("cut", "Cut halfway", 130, {"write": ["github-r2-e2-a-1"], "say": ["CUT HERE"], "sleep": 30}),
    "a job of another branch": ("door", "refs/heads/x", 1, {}),
    "nobody who approves": ("door", "nobody is asked", 1, {}),
    "no cluster": ("door", "there is no cluster", 1, {}),
    "a cluster that doesn't take the pass": ("door", "doesn't take the pass", 1, {}),
    "without the secret of the state": ("door", "AZURE_STATE_ACCOUNT", 1, {}),
    "another commit than plan checked": ("commit", "plan checked", 1, {}),
    "the storage that says no": ("restore", "refuses it", 1, {}),
    "something else in the storage": ("restore", "isn't of a campaign", 1, {}),
    "a run that leaves its folder": ("restore", "isn't of its run", 1, {}),
}
ROUND_CHANGES = {
    "a job of another branch": lambda w: setattr(w, "ref", "refs/heads/x"),
    "nobody who approves": lambda w: setattr(w, "reviewers", []),
    "no cluster": lambda w: setattr(w, "cluster", False),
    "a cluster that doesn't take the pass": lambda w: setattr(w, "refuses", 1),
    "without the secret of the state": lambda w: w.env.pop("STATE_ACCOUNT"),
    "another commit than plan checked": lambda w: w.env.update(EXPECTED="e" * 40),
    "the storage that says no": lambda w: setattr(w, "refuses_storage", 1),
    "something else in the storage": lambda w: w.blobs.update({"campaign/github/notes.txt": b"x"}),
    "a run that leaves its folder": lambda w: w.blobs.update({"campaign/github/x-r1-e2-b-1.tar.gz": packed("github-r1-e2-a-1", "github-r1-e2-b-1")}),
}
# What a campaign may get from the job, and nothing else: never the variables of Azure nor of GitHub.
GIVEN = {"PATH", "LANG", "TZ", "HOME", "KUBECONFIG", "PYTHONUNBUFFERED", "PYTHONDONTWRITEBYTECODE", "LC_CTYPE"}


def packed(*folders):
    """A run as the storage keeps it: a tar.gz with its directory."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for folder in folders:
            data = b"{}"
            info = tarfile.TarInfo(f"{folder}/done.json")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


def check_experiment():
    """campaign/pipeline.py to a GitHub, an Azure, a storage and a campaign that aren't there: yes as it has to be, no to each thing that
    is different, what was measured kept also when it is cut, and the campaign without anything of Azure nor of GitHub"""
    import unittest.mock
    sys.path[:0] = [str(HERE), str(REPO / "ci"), str(REPO / "azure"), str(REPO / "campaign")]
    import fake_experiment
    import fake_infra
    import infra
    import pipeline
    listed, wrong = tomllib.loads((HERE / "terraform.toml").read_text()), []
    homes = lambda: set(pathlib.Path(tempfile.gettempdir()).glob("experiment-*"))
    before = homes()

    def world():
        return fake_experiment.World(listed["cluster"]["creates"], listed["permission"], ROLES)

    def run(w, argv, fake=None, public=pipeline.public):
        said, output, summary = io.StringIO(), WORK / "experiment-output", WORK / "experiment-summary"
        output.unlink(missing_ok=True)
        summary.unlink(missing_ok=True)
        with unittest.mock.patch.object(infra, "http", w.http), unittest.mock.patch.object(infra, "REPO", "owner/repository"), \
                unittest.mock.patch.object(pipeline, "request", w.request), unittest.mock.patch.object(pipeline, "public", public), \
                unittest.mock.patch.object(pipeline, "EVERY", 0.3), unittest.mock.patch.object(infra.ssl, "create_default_context", lambda **_: None), \
                unittest.mock.patch.object(pipeline.ssl, "create_default_context", lambda **_: None), \
                unittest.mock.patch.multiple(pipeline, **dict(zip(("CAMPAIGN", "TABLES"), fake or (pipeline.CAMPAIGN, pipeline.TABLES)))), \
                unittest.mock.patch.dict(os.environ, w.env, clear=True), \
                unittest.mock.patch.object(sys, "argv", ["pipeline.py", *argv, "--output", str(output), "--summary", str(summary)]), \
                contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            code = pipeline.main()
        out = said.getvalue()
        return code, out, output.read_text() if output.exists() else "", summary.read_text() if summary.exists() else ""

    # The job plan.
    for what, (which, word, change) in PLANNED.items():
        w = world()
        change(w)
        code, out, output, _ = run(w, ["plan"])
        if code != (1 if which else 0):
            wrong.append(f"plan, {what}: it ends with {code}: {out.strip().splitlines()[-2:]}")
        if which and not re.search(rf"^(NO|NOT LOOKED AT), {which}: ", out, re.MULTILINE) or word not in out + output:
            wrong.append(f"plan, {what}: {which or 'it'} doesn't say «{word}»: {out.strip().splitlines()[-2:]}")
        if not which and not re.search(r"^sha=[0-9a-f]{40}$", output, re.MULTILINE):
            wrong.append(f"plan, {what}: it gives no commit to check out: {output!r}")
        if which and output:
            wrong.append(f"plan, {what}: it says no, and gives {output!r} to the jobs round")

    # The jobs round.
    for what, (which, word, code_expected, told) in ROUNDED.items():
        w, where = world(), WORK / "experiment" / re.sub(r"\W+", "-", what)
        w.env["PLAN"] = "campaign/lab/github.toml"
        # What was measured before: by the first job of the session, kept.
        w.blobs |= {"campaign/github/campaign.json": b'{"plan": "x"}', "campaign/github/github-r1-e2-a-1.tar.gz": packed("github-r1-e2-a-1")}
        w.env["EXPECTED"] = subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        ROUND_CHANGES.get(what, lambda w: None)(w)
        fake = fake_experiment.campaign(where / "fake", **told)
        cut = lambda text, real=pipeline.public: (_ for _ in ()).throw(KeyboardInterrupt) if isinstance(text, str) and "CUT HERE" in text else real(text)
        code, out, output, summary = run(w, ["round", "--cluster", "aks", "--results", str(where / "results")], fake,
                                         cut if what == "cut halfway" else pipeline.public)
        if code != code_expected:
            wrong.append(f"round, {what}: it ends with {code}, and not {code_expected}: {out.strip().splitlines()[-3:]}")
        if which and which != "cut" and not re.search(rf"^(NO|NOT LOOKED AT), {which}: ", out, re.MULTILINE) or word not in out:
            wrong.append(f"round, {what}: {which or 'it'} doesn't say «{word}»: {out.strip().splitlines()[-3:]}")
        if leaked := [s for s in (*fake_infra.SECRET, "00000000-0000-0000-0000-000000000001", "azmk8s.io", "aks-app-12345678") if s in out + summary]:
            wrong.append(f"round, {what}: {len(leaked)} identifiers of the account would be in a public log")
        if bad := [(m, n) for m, n in w.storage if m not in ("GET", "PUT") or (m == "PUT" and not n.startswith("campaign/github/"))]:
            wrong.append(f"round, {what}: it does {bad} in the storage")
        if "campaign/github/github-r1-e2-a-1.tar.gz" in w.puts:
            wrong.append(f"round, {what}: it keeps again what it found kept, unchanged")
        if told.get("write") and which in (None, "round", "cut"):
            if "campaign/github/github-r2-e2-a-1.tar.gz" not in w.puts:
                wrong.append(f"round, {what}: what it measured isn't kept: {w.puts}")
            if not (where / "results/github/github-r1-e2-a-1/done.json").exists():
                wrong.append(f"round, {what}: what was measured before isn't restored for the campaign")
            given = set(json.loads((where / "fake/env.json").read_text())) if (where / "fake/env.json").exists() else set()
            if extra := given - GIVEN:
                wrong.append(f"round, {what}: the campaign gets {', '.join(sorted(extra))}")
            argv = json.loads((where / "fake/argv.json").read_text()) if (where / "fake/argv.json").exists() else []
            if argv[:6] != ["run", "campaign/lab/github.toml", "--session", "1", "--round", "next"] or "--for" not in argv:
                wrong.append(f"round, {what}: the campaign is told {argv}")
        if what == "kept while it runs":
            # Before the run had ended, without done.json: if the job had died then, the run would still count as cut.
            kept = [data for n, data in w.written if n == "campaign/github/github-r2-e2-a-1.tar.gz"]
            with tarfile.open(fileobj=io.BytesIO(kept[0] if kept else packed("x")), mode="r:gz") as tar:
                first = tar.getnames()
            if len(kept) < 2 or "github-r2-e2-a-1/done.json" in first:
                wrong.append(f"round, {what}: it was kept {len(kept)} times, the first with {first}: while it ran it has to be kept too, or a job "
                             "that dies loses its run")
        if (code == 0) != output.startswith("measures="):
            wrong.append(f"round, {what}: it ends with {code} and gives {output[:40]!r} to the analysis")
    # What campaign.py does with it: the first round with something left, and no attempt that wouldn't end in time.
    import campaign
    plan = campaign.read_plan(REPO / "campaign/lab/github.toml")
    cells, out = campaign.cells(plan), WORK / "experiment/next"
    tried = lambda ids, times: [(out / f"github-{i}-{n}").mkdir(parents=True, exist_ok=True) for i in ids for n in range(1, times + 1)]
    first, second = [c["id"] for c in cells if c["round"] == 1], [c["id"] for c in cells if c["round"] == 2]
    out.mkdir(parents=True, exist_ok=True)
    for what, ids, times, expected in (("nothing done", [], 0, 1), ("round 1 tried three times, cut each time", first, 3, 2),
                                       ("and a run of round 1 tried twice", first[:1], -1, 1), ("all of it, three times", first + second, 3, None)):
        if times < 0:
            shutil.rmtree(out / f"github-{ids[0]}-3")
        else:
            tried(ids, times)
        if (got := campaign.next_round(out, plan, cells)) != expected:
            wrong.append(f"campaign.py, {what}: the next round is {got}, and not {expected}")
    # How campaign.py ends, which is what the job reads: a break couldn't go on (with the 1 of Python, the job would take it for a
    # round that ended, fault 68), and a time that is up isn't a break (the next job goes on with what is left).
    def up(*_):
        raise campaign.TimeUp("r2-e2-a wouldn't end within the time given")
    for what, does, expected in (("when it breaks", lambda *_: json.loads("null")["items"], 2), ("when its time is up", up, 3)):
        said = io.StringIO()
        with unittest.mock.patch.object(campaign, "run", does), contextlib.redirect_stdout(said), contextlib.redirect_stderr(said), \
                unittest.mock.patch.object(sys, "argv", ["campaign.py", "run", str(REPO / "campaign/lab/github.toml"), "--out", str(out)]):
            try:
                campaign.main()
                ended = 0
            except SystemExit as stopped:
                ended = stopped.code
            except Exception as error:
                ended = f"the 1 of Python ({error!r})"
        if ended != expected:
            wrong.append(f"campaign.py: {what} it ends with {ended}, and not {expected}: the job would take it for "
                         f"{'a round that ended with runs missing' if expected == 2 else 'a campaign that couldn' + chr(39) + 't go on'}")
    run = next(c for c in cells if c["experiment"] == "e2")
    for given, expected in ((None, True), (time.time() + 60, False), (time.time() + 3600, True)):
        if campaign.fits(given, plan, run) != expected:
            wrong.append(f"campaign.py: an attempt of {campaign.length(plan, run):.0f} s with {given and given - time.time():.0f} s left "
                         f"{'fits' if not expected else 'doesn' + chr(39) + 't fit'}")
    # What it may do in the storage is all that it can do: anything else, refused before it gets there.
    for method, blob in (("PUT", "cluster.tfstate"), ("PUT", "campaign/x/../cluster.tfstate"), ("DELETE", "campaign/x/x-r1-e2-a-1.tar.gz"),
                         ("PUT", "campaign/x/notes.txt"), ("PUT", "campaign/x/y/x-r1.tar.gz"), ("GET", "cluster.tfstate")):
        reached = []
        try:
            with unittest.mock.patch.object(pipeline, "request", lambda *asked, **_: reached.append(asked) or (201, {}, b"")):
                pipeline.Storage("nowhere", "Bearer x.y", "x").call(method, blob)
        except SystemExit:
            pass
        if reached:
            wrong.append(f"campaign/pipeline.py would do {method} {blob} in the storage")
    if left := homes() - before:
        wrong.append(f"The kubeconfig of a job is left in {', '.join(map(str, left))}")
    if wrong:
        raise Failed(*wrong)
    return f"plan, and {len(PLANNED) - 3} things different; a round, and {len(ROUNDED) - 2} things different, each one noticed, and what was measured kept"


# What can be different in an AKS that isn't there (fake_aks.py), the question that has to notice it, and a word of why.
DIFFERENT = {
    "another patch of Kubernetes": ("machines", "v1.36.9", lambda c: [setattr(c, "version", "v1.36.9")]),
    "another size": ("machines", "Standard_B2s", lambda c: [c.nodes[0]["metadata"]["labels"].update({"node.kubernetes.io/instance-type": "Standard_B2s"})]),
    "the pool of the shop without its taint": ("machines", "the taint", lambda c: [n["spec"].update(taints=[]) for n in c.nodes]),
    "two zones": ("machines", "2 zones", lambda c: [c.nodes[0]["metadata"]["labels"].update({"topology.kubernetes.io/zone": "spaincentral-2"})]),
    "a machine less": ("machines", "1 machines in the pool app", lambda c: [c.nodes.pop(0)]),
    "another cluster": ("cluster", "are of kind", lambda c: [n["spec"].update(providerID="kind://docker/boutique") for n in c.nodes]),
    "the port of Cilium with another name": ("names", "none called prometheus", lambda c: [
        p["spec"]["containers"][0]["ports"][0].update(name="metrics") for p in c.pods if p["metadata"]["labels"]["k8s-app"] == "cilium"]),
    "the agent of Cilium with another label": ("names", "0 pods with k8s-app: cilium", lambda c: [
        p["metadata"]["labels"].update({"k8s-app": "cilium-agent"}) for p in c.pods if p["metadata"]["labels"]["k8s-app"] == "cilium"]),
    "the agent of Cilium without its counters": ("names", "the counters of Cilium", lambda c: [setattr(c, "counters", "")]),
    "the DNS with another label": ("names", "no pod ready with k8s-app: kube-dns", lambda c: [
        p["metadata"]["labels"].update({"k8s-app": "dns"}) for p in c.pods if p["metadata"]["labels"]["k8s-app"] == "kube-dns"]),
    "the Service of the API server without its labels": ("names", "the Service of the API server", lambda c: [
        c.services.update(kubernetes=({}, "https"))]),
    "Cilium choosing the pod before the proxy": ("cilium", "bpf-lb-sock-hostns-only", lambda c: [c.config.update({"bpf-lb-sock-hostns-only": "false"})]),
    "another Cilium": ("cilium", "v1.20.1", lambda c: [k.update(image="cilium:v1.20.1") for p in c.pods for k in p["spec"]["containers"]]),
    "one more pod of Azure": ("reserved", "new-agent reserves 60m", lambda c: [c.pod("new-agent", n["metadata"]["name"], {"cpu": 60, "memory": 50})
                                                                                for n in c.nodes]),
    "a machine that gives out less": ("reserved", "gives out 1740m", lambda c: [n["status"]["allocatable"].update(cpu="1740m") for n in c.nodes]),
    # As it would have been left by the «no» of the first session read the wrong way: its CPU is in a container of start.
    "the list with Cilium reserving nothing": ("reserved", "cilium reserves 100m", lambda c: [c.listed["everywhere"]["cilium"].update(cpu=0)], "MEND"),
    # The containers of start run one after another, before the rest: the biggest counts, not their sum.
    "a container of start that asks for less than the containers": (None, "", lambda c: [
        p["spec"]["initContainers"].append({"name": "wait", "resources": {"requests": {"cpu": "30m", "memory": "20Mi"}}})
        for p in c.pods if p["metadata"]["labels"]["k8s-app"] == "azure-cns"]),
    "a pod without a place": ("pending", "has no place", lambda c: [c.pod("big", None, {"cpu": 9000, "memory": 1}, namespace="default")["status"].update(
        phase="Pending", conditions=[{"type": "PodScheduled", "status": "False", "message": "Insufficient cpu"}])]),
    "a disk almost full": ("disk", "deletes images", lambda c: [setattr(c, "used", 0.8)]),
    # AKS: it is only written down, since the time of the admission comes from Kyverno and istiod (ADR 0022).
    "two API servers behind an address": ("counters", "its rules say nothing", lambda c: [setattr(c, "born", [1e9, 1.1e9]), setattr(c, "jumps", 3)],
                                          "NOTE"),
    "two API servers, and their rules mixing them": ("counters", "still give numbers", lambda c: [
        setattr(c, "born", [1e9, 1.1e9]), setattr(c, "jumps", 3), setattr(c, "mixed", True)], "MEND"),
    "two API servers, started a while ago": ("counters", "went back 1", lambda c: [setattr(c, "born", [time.time() - 60, 1e9]), setattr(c, "jumps", 1)]),
    "an API server that was started again": (None, "", lambda c: [setattr(c, "born", [time.time() - 600]), setattr(c, "jumps", 1)]),
}
# What a session could leave behind, the groups that there are besides, its exit code, and a word of what azure/left.py says.
NODES = {"resourceGroup": "boutique-nodes", "name": "x"}
LEFT = {
    "nothing": ([], [], 0, "Nothing is left"),
    "a balancer that the list of the subscription doesn't have yet": (
        [NODES | {"type": "Microsoft.Network/loadBalancers", "resourceGroup": "boutique-cluster", "late": True}], [], 1, "balancers: x"),
    "the machines": ([NODES | {"type": "Microsoft.Compute/virtualMachineScaleSets"}], [], 1, "2 CPUs in spaincentral"),
    "a disk": ([NODES | {"type": "Microsoft.Compute/disks", "late": True}], [], 1, "disks: x, in boutique-nodes"),
    "a registry, which nothing here makes any more": (
        [NODES | {"type": "Microsoft.ContainerRegistry/registries", "resourceGroup": "boutique-cluster"}], [], 1, "0.15 €"),
    "the group of the registry of Azure, empty": ([], ["boutique-registry"], 1, "terraform/bootstrap.sh deletes it"),
    "what Azure makes by itself with a network": ([NODES | {"type": "Microsoft.Network/networkWatchers", "resourceGroup": "NetworkWatcherRG"}], [], 0,
                                                  "Nothing is left"),
}


def check_session():
    """The questions of a session in Azure, to one that isn't there: yes to what was planned, and no to each thing different"""
    sys.path[:0] = [str(HERE), str(REPO / "azure")]
    import check
    import fake_aks
    plan, capacity = tomllib.loads((REPO / "azure/aks.toml").read_text()), tomllib.loads((HERE / "capacity.toml").read_text())
    wrong = []
    # What it asks for is what Terraform creates.
    cluster = planned()[0].get("cluster")
    if not cluster:
        raise Failed("Not looked at: the machines are in terraform/cluster, which has already failed")
    this, app = cluster[0]["azurerm_kubernetes_cluster.this"], cluster[0]["azurerm_kubernetes_cluster_node_pool.app"]
    pools = {p["name"]: {"machines": p["node_count"], "size": p["vm_size"], "taint": ",".join(p.get("node_taints") or [])}
             for p in (app, this["default_node_pool"][0])}
    if pools != plan["pools"]:
        wrong.append(f"azure/aks.toml asks for {plan['pools']}, and terraform/cluster creates {pools}")
    if f"--context {plan['context']} " not in (TERRAFORM / "cluster/main.tf").read_text():
        wrong.append(f"terraform/cluster doesn't call {plan['context']} to its context, as azure/aks.toml does")
    # The questions that only read. No waiting: nothing here changes by itself.
    check.SETTLE = 0
    reading = ("cluster", "machines", "names", "cilium", "reserved", "pending", "disk", "counters")
    for what, (which, word, change, *means) in {"as it was planned": (None, "", lambda c: None), **DIFFERENT}.items():
        aks = fake_aks.Cluster(plan, capacity, f"v{KUBERNETES}")
        change(aks)
        check.get, check.kubectl, session = aks.get, aks.kubectl, check.Session("aks", "ci")
        session.ask, session.capacity = aks.ask, aks.listed
        answers = {name: check.answer(session, name) for name in reading}
        for name, a in answers.items():
            # One thing different may be noticed by others too, and as it was planned, by nobody.
            expected = {"no"} if name == which else {"yes"} if which is None else {"yes", "no"}
            if a["answer"] not in expected:
                wrong.append(f"{what}: {name} says {a['answer']}: {a['said']}")
        if which and word not in answers[which]["said"]:
            wrong.append(f"{what}: {which} doesn't say why, only «{answers[which]['said']}»")
        if means and answers[which].get("means") != getattr(check, means[0]):
            wrong.append(f"{what}: the «no» of {which} means «{answers[which].get('means')}», and not «{getattr(check, means[0])}»")
        if fake_aks.IDENTIFIER in json.dumps(check.public(session.record)) + json.dumps(check.public(answers)):
            wrong.append(f"{what}: an identifier of the account would be written down")
    secret = f"{fake_aks.IDENTIFIER} boutique0a1b2c3d.azurecr.io/x boutique-k2j4.hcp.spaincentral.azmk8s.io me@example.org 20.1.2.3:443 10.96.0.10 v1.19.6"
    if check.public(secret) != "<identifier> <registry>/x <API server> <email> <address>:443 10.96.0.10 v1.19.6":
        wrong.append(f"What is written down would say whose account it is: {check.public(secret)}")

    # The end.
    env, memory, _ = bootstrapped()
    before = json.loads(memory.read_text())
    # With a name of its own: by default it writes into the answers of the day, and on the day of a session those are real.
    ask = lambda: run("python3", REPO / "azure/left.py", "--wait", "0", "--name", "ci-never", env=env)
    for what, (things, groups, code, word) in LEFT.items():
        memory.write_text(json.dumps(before | {"left": things, "groups": before["groups"] + groups}))
        out = ask()
        if out.returncode != code or word not in out.stdout:
            wrong.append(f"With {what} left, azure/left.py ends with {out.returncode}, and not {code}: {(out.stdout + out.stderr).strip()}")
    memory.unlink()
    if (out := ask()).returncode != 2:
        wrong.append(f"In an account that isn't this one, azure/left.py ends with {out.returncode}: {out.stdout.strip()}")
    memory.write_text(json.dumps(before))
    if wrong:
        raise Failed(*wrong)
    noticed = sum(which is not None for which, *_ in DIFFERENT.values())
    return f"{noticed} differences noticed in a cluster, and {len(LEFT) + 1} ends of a session"


def backends():
    """The folders of terraform/ whose state is in Azure: those that a session creates, and destroys."""
    return {p.parent.name for p in TERRAFORM.glob("*/versions.tf") if 'backend "azurerm"' in p.read_text()}


def pretend(where, change):
    """A Terraform (fake_terraform.py) and an Azure (fake_azure.py) that aren't there, in a folder: each folder of terraform/
    has in its code what ci/terraform.toml lists, the cluster with the values of its first test; the budget is there, as it
    always is; and whoever tries it changes what it wants. The env that takes the scripts to them, and their two files."""
    sys.path[:0] = [str(HERE), str(REPO / "azure"), str(TERRAFORM)]
    import session
    listed, cluster = tomllib.loads((HERE / "terraform.toml").read_text()), (planned()[0].get("cluster") or ({},))[0]
    env, memory, _ = bootstrapped()
    (where / "bin").mkdir(parents=True)
    shutil.copy(HERE / "fake_terraform.py", where / "bin/terraform")
    (where / "bin/terraform").chmod(0o755)
    code = {name: {prefix + a: cluster.get(a, {}) if name == "cluster" else {} for a in listed[key]["creates"]}
            for name, (key, prefix) in session.FOLDERS.items()}
    terraform, azure = {"code": code, "state": {"budget": list(code["budget"])}}, json.loads(memory.read_text())
    change(terraform, azure)
    files = where / "terraform.json", where / "azure.json"
    for file, what in zip(files, (terraform, azure)):
        file.write_text(json.dumps(what))
    (where / "state.tfbackend").write_text('storage_account_name = "boutiquestate0a1b2c3d"\n')
    env = env | {"PATH": f"{where / 'bin'}:{env['PATH']}", "FAKE_TERRAFORM": str(files[0]), "FAKE_AZURE": str(files[1]), "HOME": str(where / "home")}
    env.pop("ARM_SUBSCRIPTION_ID", None)
    return env, files


STORAGE = "https://storage.azure.com/"
NETWORK = "azurerm_virtual_network.this"
# A whole session as terraform/session.py goes through it: each step, with its exit code; and «there», with what the state of
# that folder has then.
SESSION = [("create", "budget", 0), ("create", "cluster", 0), ("there", "cluster", 0),
           ("apply", "cluster", 0), ("there", "cluster", 6), ("create", "argocd", 0), ("there", "argocd", 4),
           ("destroy", "argocd", 0), ("destroy", "cluster", 0),
           ("there", "argocd", 0), ("there", "cluster", 0), ("there", "budget", 1)]
# What can be different when a session creates or destroys: how the Terraform and the Azure that aren't there change, the
# steps, and the words that say why.
STEPS = {
    "as it has to be": (lambda t, a: None, SESSION, ("Nothing to change", "waits for the author's yes", "(app)", "Done")),
    "one resource more": (lambda t, a: t["code"]["cluster"].update({"azurerm_public_ip.extra": {}}), [("create", "cluster", 1)],
                          ("as well azurerm_public_ip.extra",)),
    "one resource less": (lambda t, a: t["code"]["cluster"].pop("azurerm_subnet.nodes"), [("create", "cluster", 1)],
                          ("wouldn't create azurerm_subnet.nodes",)),
    "another name": (lambda t, a: t["code"]["cluster"].update({"azurerm_subnet.machines": t["code"]["cluster"].pop("azurerm_subnet.nodes")}),
                     [("create", "cluster", 1)], ("as well azurerm_subnet.machines", "wouldn't create azurerm_subnet.nodes")),
    "a state that isn't the expected one": (lambda t, a: t["state"].update(cluster=[*t["code"]["cluster"], "azurerm_public_ip.extra"]),
                                            [("destroy", "cluster", 1), ("there", "cluster", 7)], ("isn't the state that was expected",)),
    "a destroy that would leave something": (lambda t, a: [t["state"].update(cluster=list(t["code"]["cluster"])), t.update(keeps={"cluster": [NETWORK]})],
                                             [("destroy", "cluster", 1), ("there", "cluster", 6)], (f"would leave {NETWORK}",)),
    "something there that it would change": (lambda t, a: [t["state"].update(cluster=[NETWORK]), t.update(changes={"cluster": {NETWORK: ["update"]}})],
                                             [("create", "cluster", 1)], ("would change what is there",)),
    "a create cut halfway": (lambda t, a: t["state"].update(cluster=[NETWORK]), [("create", "cluster", 0), ("apply", "cluster", 0), ("there", "cluster", 6)],
                             ("1 of them are already there",)),
    "without the second factor": (lambda t, a: a.update(without=["arm"]), [("create", "budget", 1)], ("without the second factor",)),
    "without it in the pass asked again": (lambda t, a: a.update(without=[STORAGE]), [("destroy", "cluster", 1)], ("without the second factor",)),
    "nobody in Azure": (lambda t, a: a.update(without=["all"]), [("create", "budget", 1)], ("az gives no pass",)),
    "a plan changed once checked": (lambda t, a: None, [("create", "cluster", 0), ("change", "cluster", 0), ("apply", "cluster", 1), ("there", "cluster", 0)],
                                    ("isn't the one that was checked",)),
    "a yes without a plan": (lambda t, a: None, [("apply", "cluster", 1)], ("no checked plan",)),
}


def check_steps():
    """terraform/session.py, to a Terraform and an Azure that aren't there: it applies only the plan that was checked, and says no to each thing different"""
    import unittest.mock
    sys.path[:0] = [str(HERE), str(REPO / "azure"), str(TERRAFORM)]
    import session
    wrong = []
    if set(session.FOLDERS) != backends():
        wrong.append(f"terraform/session.py knows {', '.join(sorted(session.FOLDERS))}, and the folders with their state in Azure are {', '.join(sorted(backends()))}")
    if session.PLANS.resolve().is_relative_to(REPO):
        wrong.append(f"The plans would be written inside the repository, in {session.PLANS}, and they say whose the account is")
    for what, (change, steps, words) in STEPS.items():
        where = WORK / "steps" / re.sub(r"\W+", "-", what)
        env, (memory, azure) = pretend(where, change)
        plans, said = where / "plans", io.StringIO()
        with unittest.mock.patch.multiple(session, PLANS=plans, BACKEND=where / "state.tfbackend"), \
                unittest.mock.patch.dict(os.environ, env, clear=True), contextlib.redirect_stdout(said):
            for command, folder, expected in steps:
                if command == "there":
                    got = len(json.loads(memory.read_text())["state"].get(folder, []))
                elif command == "change":
                    (plans / f"{folder}.tfplan").write_text((plans / f"{folder}.tfplan").read_text() + " ")
                    continue
                else:
                    got = session.step(command, folder, ["-var", "revision=main"] if folder == "argocd" and command != "apply" else [])
                if got != expected:
                    wrong.append(f"{what}: {command} {folder} gives {got}, and not {expected}: {' '.join(said.getvalue().strip().splitlines()[-2:])}")
        text, remembered = said.getvalue(), json.loads(memory.read_text())
        wrong += [f"{what}: it doesn't say «{word}»: {' '.join(text.strip().splitlines()[-2:])}" for word in words if word not in text]
        if "00000000-" in text:
            wrong.append(f"{what}: what it prints says whose the account is")
        if left := sorted(p.name for p in plans.glob("*")) if plans.exists() else []:
            wrong.append(f"{what}: it leaves {', '.join(left)}, which say whose the account is")
        checked = {(file, fingerprint) for _, file, fingerprint in remembered.get("planned", [])}
        for folder, file, fingerprint in remembered.get("applied", []):
            if (file, fingerprint) not in checked or pathlib.Path(file).resolve().is_relative_to(REPO):
                wrong.append(f"{what}: it applies terraform/{folder} from a file that isn't the plan that was checked: {file}")
        for folder, command in remembered.get("ran", []):
            if command.split()[0] == "destroy" or "-auto-approve" in command:
                wrong.append(f"{what}: it tells Terraform «{command}» in terraform/{folder}, which checks nothing and asks nothing")
        if json.loads(azure.read_text()).get("without") and any(command.startswith("plan") for _, command in remembered.get("ran", [])):
            wrong.append(f"{what}: it plans before it knows that the pass has the second factor")
    if wrong:
        raise Failed(*wrong)
    return f"a whole session, and {len(STEPS) - 1} things different, each one noticed"


# What the net can find when it goes off (terraform/net.py): how the Terraform and the Azure that aren't there change, its exit
# code, and what it writes. And two nets that aren't the one that was decided, which this check has to notice.
CLUSTER = {"type": "Microsoft.ContainerService/managedClusters", "name": "boutique", "resourceGroup": "boutique-cluster"}
NETS = {
    "as it was armed": (lambda t, a: None, 0, "Azure says that nothing is left"),
    "a cluster that fails twice": (lambda t, a: t.update(fails={"cluster": 2}), 0, "cluster, try 3 of 3: destroyed"),
    "a cluster that doesn't go": (lambda t, a: t.update(fails={"cluster": 3}), 1, "SOMETHING MAY BE LEFT (cluster)"),
    "an Azure that doesn't let it in": (lambda t, a: a.update(without=["all"]), 1, "NOBODY COULD GET IN"),
    "a cluster that Terraform doesn't know of": (lambda t, a: a.update(left=[CLUSTER]), 1, "STILL THERE"),
}
BROKEN = {"the order changed": lambda order: (order[1], order[0], *order[2:]), "a folder left out": lambda order: order[:-1]}


def check_net():
    """terraform/net.py, to a Terraform and an Azure that aren't there: it destroys what ci/terraform.toml says, in its order, and then asks Azure"""
    import unittest.mock
    sys.path[:0] = [str(HERE), str(REPO / "azure"), str(TERRAFORM)]
    import net
    import session
    decided = tomllib.loads((HERE / "terraform.toml").read_text())["net"]
    wrong = []
    if missing := backends() - set(decided["destroys"]) - set(decided["never"]):
        wrong.append(f"terraform/{', terraform/'.join(sorted(missing))} has its state in Azure, and ci/terraform.toml doesn't say whether the net destroys it")
    full = lambda t, a: t["state"].update({name: list(code) for name, code in t["code"].items()})

    def goes_off(what, change, order):
        where = WORK / "net" / re.sub(r"\W+", "-", what)
        env, (memory, _) = pretend(where, lambda t, a: [full(t, a), change(t, a)])
        with unittest.mock.patch.multiple(net, ORDER=order, BACKEND=where / "state.tfbackend", ASK=["--wait", "0", "--name", "ci-never"]), \
                unittest.mock.patch.dict(os.environ, env, clear=True), unittest.mock.patch("time.sleep"), contextlib.redirect_stdout(io.StringIO()):
            code = net.fire()
        remembered, log = json.loads(memory.read_text()), (where / "home/.local/state/boutique-net/log").read_text()
        return code, log, list(dict.fromkeys(f for f, command in remembered.get("ran", []) if command.startswith("destroy"))), remembered

    def against(destroyed):
        return [] if destroyed == decided["destroys"] else [
            f"it destroys {', then '.join(destroyed) or 'nothing'}, and ci/terraform.toml says {', then '.join(decided['destroys'])}"]

    for what, (change, expected, word) in NETS.items():
        code, log, destroyed, remembered = goes_off(what, change, net.ORDER)
        if code != expected:
            wrong.append(f"{what}: it ends with {code}, and not {expected}: {log.strip().splitlines()[-1]}")
        if word not in log:
            wrong.append(f"{what}: it doesn't write «{word}»: {log.strip().splitlines()[-1]}")
        if "00000000-" in log:
            wrong.append(f"{what}: its log says whose the account is")
        if touched := {f for f, _ in remembered.get("ran", []) if f in decided["never"]}:
            wrong.append(f"{what}: it touches {', '.join(sorted(touched))}, which it never should")
        if "let it in" in what:
            wrong += [f"{what}: it destroys {', '.join(destroyed)}, without a pass"] if destroyed else []
        else:
            wrong += [f"{what}: {w}" for w in against(destroyed)]
        if code == 0 and (kept := [f for f in decided["destroys"] if remembered["state"].get(f)] + [f for f in decided["never"] if not remembered["state"].get(f)]):
            wrong.append(f"{what}: it says that it has run, and the states of {', '.join(kept)} aren't as they should")
    for what, breaks in BROKEN.items():
        if not against(goes_off(what, lambda t, a: None, breaks(net.ORDER))[2]):
            wrong.append(f"With {what}, this check would say nothing")
    if set(session.FOLDERS) - set(decided["never"]) != set(net.ORDER):
        wrong.append(f"The net knows {', '.join(net.ORDER)}, and a session creates in {', '.join(sorted(set(session.FOLDERS) - set(decided['never'])))}")
    if wrong:
        raise Failed(*wrong)
    return f"{' then '.join(decided['destroys'])}, then Azure; {len(NETS) - 1} things that it finds, and {len(BROKEN)} nets that aren't this one, noticed"


@once
def questions():
    """azure/check.py, the questions of a session: its count of what a pod reserves is also that of the CI."""
    sys.path[:0] = [str(HERE), str(REPO / "azure")]
    import check
    return check


def reserved(spec, given=None, proxy=None):
    """What the scheduler counts for a pod, in millicores and MiB (azure/check.py, requested): with what the LimitRange of
    its namespace gives to a container that doesn't say it (given), and the Istio proxy where the mesh adds it, as a
    container of start that goes on running."""
    spec = copy.deepcopy(spec)
    for container in spec["containers"] + spec.get("initContainers", []):
        resources = container.setdefault("resources", {})
        requests = resources.setdefault("requests", {})
        for what in ("cpu", "memory"):
            # A container that only says its limit reserves that; one that says nothing, what the LimitRange gives.
            requests.setdefault(what, resources.get("limits", {}).get(what, (given or {}).get(what, 0)))
    if proxy:
        spec.setdefault("initContainers", []).append({"name": "istio-proxy", "restartPolicy": "Always", "resources": {"requests": proxy}})
    return questions().requested(spec)


def check_capacity():
    """What is reserved fits in the machines of AKS, with what Azure puts in them (ci/capacity.toml)"""
    plan = tomllib.loads((HERE / "capacity.toml").read_text())
    cluster = planned()[0].get("cluster")
    if not cluster:
        raise Failed("Not looked at: the machines are in terraform/cluster, which has already failed")
    app, tools = (cluster[0]["azurerm_kubernetes_cluster_node_pool.app"],
                  cluster[0]["azurerm_kubernetes_cluster.this"]["default_node_pool"][0])
    sizes = {s: (int(c), int(m)) for s, c, m in re.findall(r"(Standard_\w+)\s+= \{.*?cpus = (\d+), memory = (\d+)",
                                                          (TERRAFORM / "cluster/limits.tf").read_text())}
    room = {}
    for pool, machine in (("app", app), ("carga", tools)):
        cpus, memory = sizes[machine["vm_size"]]
        if not machine.get("max_pods"):
            raise Failed(f"{pool}: it doesn't say how many pods it may have (max_pods). Azure would say 250, and keep a quarter "
                         "of the memory of the machine for them")
        kept = min(plan["kept"]["memory_for_each_pod"] * machine["max_pods"] + plan["kept"]["memory"], 250 * memory)
        room[pool] = [1000 * cpus - plan["kept"]["cpu"][str(cpus)],
                      1024 * memory - kept * 1e6 / 2**20 - plan["kept"]["eviction"]]
    # Who reserves what: in every machine, in that of the tools, and in those of the shop.
    of_azure = lambda pool: {name: [r["cpu"], r["memory"]] for name, r in plan[pool].items()}
    inside = {"app": of_azure("everywhere"), "carga": of_azure("everywhere") | of_azure("carga")}
    proxy = to_dict((REPO / "kind/istiod-values.yaml").read_text())["global"]["proxy"]["resources"]["requests"]
    for text, *_ in charts(True).values():
        for o in objects(text):
            who, spec = o["metadata"]["name"], o.get("spec", {})
            if o["kind"] == "Prometheus":       # its operator makes the pod
                inside["carga"][who] = reserved({"containers": [{"resources": spec.get("resources", {})}]})
            if o["kind"] == "Gateway":          # istiod makes its Deployment: a proxy, as in every pod of the mesh
                inside["carga"][f"{who} (the entrance)"] = reserved({"containers": [{"resources": {"requests": proxy}}]})
            if o["kind"] not in ("Deployment", "StatefulSet", "DaemonSet"):
                continue
            pod = spec["template"]["spec"]
            each = reserved(pod)
            if o["kind"] != "DaemonSet":
                inside["carga"][who] = [n * (spec.get("replicas") or 1) for n in each]
                continue
            if pod.get("nodeSelector", {}).get("pool") != "app":
                inside["carga"][who] = each
            inside["app"][who] = each
    for role in ("load", "witness"):
        cpu, memory = re.search(rf"^\s+{role}\) .* RESERVED=(\S+) MEMORY=(\S+)", (REPO / "k6/run.sh").read_text(),
                                re.MULTILINE).groups()
        inside["carga"][f"k6 ({role})"] = reserved({"containers": [{"resources": {"requests": {"cpu": cpu, "memory": memory}}}]}, proxy=proxy)
    # E3, next to each scenario, one part at a time (they never run together): the noisy neighbor, next to a pod of
    # frontend; and the three pods of the intruder, together on one machine. They say less than a pod of the shop, and
    # in B and D the LimitRange gives them the rest: with the 100m that it gives, the intruder didn't fit next to D in
    # AKS (first session).
    e3 = {"the noisy neighbor": objects((REPO / "isolation/e3-neighbor.yaml").read_text()),
          "the intruder": objects((REPO / "isolation/e3-intruder.yaml").read_text())}
    used = lambda machine: sum(r[0] for r in machine.values())
    fullest = {"carga": ("", inside["carga"])}
    def placed(machines, scenario):
        """The pods of a scenario on its two machines: the pairs, one on each; the others, where there is more room. And
        how its namespace asks: what its LimitRange gives, and the proxy."""
        these = objects(scenarios()[scenario])
        mesh = any(o["metadata"].get("labels", {}).get("istio-injection") == "enabled" for o in these if o["kind"] == "Namespace")
        given = next((part.get("defaultRequest", part.get("default")) for o in these if o["kind"] == "LimitRange"
                      for part in o["spec"]["limits"] if part["type"] == "Container"), None)
        asks = lambda pod: reserved(pod["spec"], given, mesh and pod["metadata"].get("labels", {}).get("sidecar.istio.io/inject") != "false" and proxy)
        alone = {}
        for o in (o for o in these if o["kind"] == "Deployment"):
            each = asks(o["spec"]["template"])
            if o["spec"].get("replicas", 1) == len(machines):
                for machine in machines:
                    machine[f"{scenario}/{o['metadata']['name']}"] = each
            else:
                alone[f"{scenario}/{o['metadata']['name']}"] = each
        for who, each in sorted(alone.items(), key=lambda a: -a[1][0]):
            min(machines, key=used)[who] = each
        return asks, these

    for scenario in (s for s in scenarios() if s != "staging"):
        machines = [dict(inside["app"]) for _ in range(app["node_count"])]
        asks, _ = placed(machines, scenario)
        # Then each part of E3 where the scheduler would put it: of the machines where it may go, that with more room.
        for part, pods in e3.items():
            where = [m for m in machines if f"{scenario}/frontend" in m] if part == "the noisy neighbor" else machines
            chosen = min(where, key=used)
            top = max((m | {p["metadata"]["name"]: asks(p) for p in pods} if m is chosen else m for m in machines), key=used)
            if used(top) > used(fullest.get("app", ("", {}))[1]):
                fullest["app"] = (f", with scenario {scenario} and {part}", top)
    # The staging of the CD, next to what may play production while it lasts, A or C (azure/staging.py, NEIGHBORS): never
    # with E3, nor with another scenario. Its test goes to carga, where it takes less than k6, which never runs with it.
    sys.path[:0] = [str(REPO / "azure")]
    import staging
    staged = 0
    for neighbor in sorted(staging.NEIGHBORS):
        machines = [dict(inside["app"]) for _ in range(app["node_count"])]
        placed(machines, neighbor.removeprefix("boutique-"))
        asks, these = placed(machines, "staging")
        top = max(machines, key=used)
        staged = max(staged, used(top))
        if used(top) > used(fullest.get("app", ("", {}))[1]):
            fullest["app"] = (f", with the staging next to {neighbor}", top)
        test = sum(asks(o["spec"]["template"])[0] for o in these if o["kind"] == "Job")
        if test > inside["carga"]["k6 (load)"][0] + inside["carga"]["k6 (witness)"][0]:
            fullest["carga"] = (", with the test of the staging", {**inside["carga"], "the test of the staging": [test, 0]})
    wrong, said = [], []
    for pool, (when, these) in sorted(fullest.items()):
        for i, (what, unit) in enumerate((("CPU", "m"), ("memory", " MiB"))):
            total = sum(r[i] for r in these.values())
            said.append(f"{pool}: {total:.0f} of {room[pool][i]:.0f}{unit}")
            if total > room[pool][i]:
                most = ", ".join(f"{who} {r[i]:.0f}" for who, r in sorted(these.items(), key=lambda a: -a[1][i])[:6])
                wrong.append(f"{pool}{when}: {total:.0f}{unit} of {what} reserved, and the machine has {room[pool][i]:.0f}: a pod "
                             f"would stay Pending. Who reserves the most: {most}")
    if wrong:
        raise Failed(*wrong)
    return ", ".join(said) + f"; the staging next to A or C, at most {staged:.0f} of {room['app'][0]:.0f}m"


WORDS = {"and", "bool", "by", "group_left", "group_right", "ignoring", "offset", "on", "or", "unless", "without"}


def metrics(query):
    """The metrics that a query of Prometheus reads."""
    for what in (r'"[^"]*"', r"\{[^}]*\}", r"\[[^\]]*\]",
                 r"\b(by|on|without|ignoring|group_left|group_right)\s*\([^)]*\)"):
        query = re.sub(what, "", query)
    return set(re.findall(r"(?<![\w:.$])([a-zA-Z_:][\w:]*)\b(?!\s*\()", query)) - WORDS


def kept():
    """Of which metrics something is kept, as functions that say whether one is. Prometheus keeps only what is on
    the list of its source (kind/prometheus-values.yaml, observability/monitors.yaml)."""
    tests = [lambda m: m.startswith("k6_")]     # k6 sends its own, and all of them are kept
    everything = objects(kustomizations()["observability"]) + objects(charts()["kube-prometheus-stack"][0])
    for monitor in everything:
        for endpoint in monitor["spec"].get("endpoints", []) + monitor["spec"].get("podMetricsEndpoints", []) \
                if monitor["kind"] in ("ServiceMonitor", "PodMonitor") else []:
            for rule in endpoint.get("metricRelabelings", []):
                if rule.get("action") == "keep" and rule["sourceLabels"][0] == "__name__":
                    # With a second label after the name, any value of it that the list may ask for.
                    ends = [""] if len(rule["sourceLabels"]) == 1 else [";pods", ";server"]
                    tests.append(lambda m, r=rule["regex"], e=ends: any(re.fullmatch(r, m + x) for x in e))
        # kube-state-metrics has its list in the arguments of its container.
        if monitor["kind"] == "Deployment" and "kube-state-metrics" in monitor["metadata"]["name"]:
            for argument in monitor["spec"]["template"]["spec"]["containers"][0]["args"]:
                if argument.startswith("--metric-allowlist="):
                    allowed = argument.partition("=")[2].split(",")
                    tests.append(lambda m, a=allowed: m in a)
    return tests


def check_queries():
    """The rules of Prometheus and the queries of the dashboards are right, and what they read is kept"""
    rules = next(o for o in objects(kustomizations()["observability"]) if o["kind"] == "PrometheusRule")["spec"]
    recorded = {r["record"]: r["expr"] for g in rules["groups"] for r in g["rules"]}
    panels, wrong = {}, []
    for path in sorted(REPO.glob("observability/dashboards/*.json")):
        for panel in json.loads(path.read_text())["panels"]:
            for target in panel.get("targets", []):
                # What Grafana fills in, with anything.
                query = re.sub(r"\$\{[^}]*\}", "1", target["expr"]).replace("$namespace", "x")
                panels[f"{path.name}: {panel['title']}: {target['refId']}"] = query
    both = {"groups": [*rules["groups"], {"name": "panels", "rules": [
        {"record": f"panel_{i}", "expr": query} for i, query in enumerate(panels.values())]}]}
    out = run("promtool", "check", "rules", "--lint=none", input=json.dumps(both))
    if out.returncode:
        wrong += [line.strip() for line in (out.stdout + out.stderr).splitlines() if "error" in line.lower()]
    # A query about a metric that isn't there is empty, without an error (fault 33).
    tests = kept()
    for who, query in [*(("rule " + r, q) for r, q in recorded.items()), *panels.items()]:
        for metric in sorted(metrics(query)):
            if ":" in metric and metric not in recorded:
                wrong.append(f"{who}: no rule records {metric}")
            elif ":" not in metric and not any(test(metric) for test in tests):
                wrong.append(f"{who}: Prometheus doesn't keep {metric}: it isn't on the list of any source")
    # The scripts of the experiment ask for the rules by name too.
    for path in sorted(p for folder in ("azure", "campaign", "chaos", "isolation", "k6") for p in REPO.glob(f"{folder}/*.py")):
        for metric in set(re.findall(r"\b[a-z_]+:[a-z0-9_]+:[a-z0-9_]+\b", re.sub(r"\burn:\S+", "", path.read_text()))) - recorded.keys():
            wrong.append(f"{relative(path)}: no rule records {metric}")
    if wrong:
        raise Failed(*wrong)
    return f"{len(recorded)} rules, {len(panels)} queries of the dashboards"


def check_autoscaling():
    """The autoscaler of the demo reads the container that it has to, in D and within its quota; and its script says yes and
    no to each thing as it has to"""
    sys.path[:0] = [str(REPO / "autoscaling"), str(REPO / "isolation")]
    import demo
    import e3
    hpa = objects((REPO / "autoscaling/hpa-frontend.yaml").read_text())[0]
    spec, d, wrong = hpa["spec"], objects(scenarios()["d"]), []
    target = spec["scaleTargetRef"]
    deployment = next((o for o in d if o["kind"] == target["kind"] and o["metadata"]["name"] == target["name"]), None)
    if deployment is None:
        raise Failed(f"autoscaling/hpa-frontend.yaml: D has no {target['kind']} {target['name']}")
    pod = deployment["spec"]["template"]["spec"]
    for metric in spec["metrics"]:
        if metric["type"] != "ContainerResource":
            wrong.append(f"autoscaling/hpa-frontend.yaml: a metric of the whole pod ({metric['type']}) reads the proxy of Istio too, "
                         "which reserves 20m and uses more than the app: the autoscaler would follow the proxy (fault 71)")
            continue
        what = metric["containerResource"]
        container = next((c for c in pod["containers"] if c["name"] == what["container"]), None)
        if container is None:
            wrong.append(f"autoscaling/hpa-frontend.yaml: {target['name']} has no container {what['container']} in D")
        elif what["target"]["type"] == "Utilization" and what["name"] not in container.get("resources", {}).get("requests", {}):
            wrong.append(f"autoscaling/hpa-frontend.yaml: {what['container']} reserves no {what['name']} in D, and a share of "
                         "nothing can't be read: the autoscaler would do nothing (fault 71)")
    # Whom the autoscaler asks: metrics-server, in kind by Argo CD, and in AKS none of ours, since AKS brings its own and two
    # would fight for the same API.
    for aks, expected in ((False, 1), (True, 0)):
        found = [a["metadata"]["name"] for a in applications(aks) if a["kind"] == "Application" and any(
            s.get("chart") == "metrics-server" for s in a["spec"].get("sources", [a["spec"].get("source", {})]))]
        if len(found) != expected:
            wrong.append(f"argocd: {len(found)} applications install metrics-server in {'AKS' if aks else 'kind'}, and it has to be "
                         f"{expected}: {'AKS brings its own' if aks else 'without it, the autoscaler reads nothing (fault 70)'}")
    if spec["minReplicas"] != deployment["spec"].get("replicas", 1):
        wrong.append(f"autoscaling/hpa-frontend.yaml: its minimum is {spec['minReplicas']}, and D has "
                     f"{deployment['spec'].get('replicas', 1)} pods of {target['name']}")
    # At its maximum, the quota of D still lets in one pod more of frontend, for its rollout or the replacement of a dead
    # one: it never stops the autoscaler (AGENTS.md, Task 9). Each pod with the proxy that the mesh adds to it.
    proxy = to_dict((REPO / "kind/istiod-values.yaml").read_text())["global"]["proxy"]["resources"]
    hard = next(o for o in d if o["kind"] == "ResourceQuota")["spec"]["hard"]
    keys = ("pods", "requests.cpu", "requests.memory", "limits.cpu", "limits.memory")
    amount = lambda key, text: int(text) if key == "pods" else e3.cpu(str(text)) if key.endswith("cpu") else questions().mebibytes(text)

    def cost(template):
        each = [1, 0.0, 0.0, 0.0, 0.0]
        for c in template["containers"] + [{"resources": proxy}]:
            for i, key in enumerate(keys[1:], 1):
                side, what = key.split(".")
                each[i] += amount(key, c.get("resources", {}).get(side, {}).get(what, "0"))
        return each
    used = [0] * 5
    for o in (o for o in d if o["kind"] == "Deployment"):
        used = [u + o["spec"].get("replicas", 1) * c for u, c in zip(used, cost(o["spec"]["template"]["spec"]))]
    one = cost(pod)
    room = min(math.floor((amount(k, hard[k]) - u) / c) for k, u, c in zip(keys, used, one) if c)
    most = spec["minReplicas"] + room - 1
    if spec["maxReplicas"] > most:
        wrong.append(f"autoscaling/hpa-frontend.yaml: at its {spec['maxReplicas']} pods the quota of D wouldn't let in one more "
                     f"of {target['name']}: it has room for {most} and that one")
    # The script reads the same file: what it says it asked for is what the file asks for.
    read, first = demo.hpa_file(), spec["metrics"][0].get("containerResource", spec["metrics"][0].get("resource", {}))
    if read != {"min": spec["minReplicas"], "max": spec["maxReplicas"], "container": first.get("container"),
                "target": first.get("target", {}).get("averageUtilization")}:
        wrong.append(f"autoscaling/demo.py reads in hpa-frontend.yaml {read}, which isn't what the file says")

    # Its judgement, with runs made up: one as it has to be, and then each thing different.
    def rows(pods, start=1000.0, reads="True"):
        return [{"time": f"t{i}", "unix": start + 5 * i, "replicas": n, "ready": n, "desired": n, "utilization": 50,
                 "reads": reads, "why": "ValidMetricFound" if reads == "True" else "FailedGetContainerResourceMetric"}
                for i, n in enumerate(pods)]
    k6 = lambda dropped=0: {"steps": [{"step": "s01", "rate": 20, "p95": 30.0, "failed": 0, "dropped": 0},
                                      {"step": "s02", "rate": 40, "p95": 40.0, "failed": 0, "dropped": dropped}],
                            "saturation": 40, "reason": "every step held"}
    good = {"fixed": {"readings": rows([2] * 12), "summary": k6(), "problems": [], "k6_start": 1000.0, "load_end": 1055.0},
            "autoscaled": {"readings": rows([2, 2, 3, 4, 4, 4, 4, 3, 2, 2]), "summary": k6(), "first_reading": 30.0,
                           "problems": ["the application boutique-d is OutOfSync and Healthy: Argo CD gives no reason",
                                        "frontend was changed 3 times since it was created"],
                           "out_of_sync": ["Deployment/frontend"], "k6_start": 1000.0, "load_end": 1027.0}}
    asked = {"min": 2, "max": 8, "container": "server", "target": 80}

    def changed(run, **what):
        results = copy.deepcopy(good)
        results[run] |= what
        return results
    cases = {
        "as it has to be": (good, None, set()),
        "no metrics-server": (good, "there is no metrics-server: the autoscaler would read nothing (fault 70)", {"metrics"}),
        "frontend moved without the autoscaler": (changed("fixed", readings=rows([2, 2, 3, 3, 2])), None, {"fixed"}),
        "a pod of frontend not ready without it": (changed("fixed", readings=rows([2, 2, 2]) + [rows([2])[0] | {"unix": 1020, "ready": 1}]), None, {"fixed"}),
        "the autoscaler never read": (changed("autoscaled", readings=rows([2] * 10, reads="False"), first_reading=None), None, {"reads", "up"}),
        "a reading missed in the middle": (changed("autoscaled", readings=rows([2, 2, 3]) + rows([3], 1015, "False") + rows([3, 2, 2], 1020)), None, {"reads"}),
        "it never added a pod": (changed("autoscaled", readings=rows([2] * 10)), None, {"up"}),
        "more pods than its maximum": (changed("autoscaled", readings=rows([2, 5, 9, 9, 9, 9, 9, 2, 2, 2])), None, {"up"}),
        "never back to its minimum": (changed("autoscaled", readings=rows([2, 2, 3, 4, 4, 4, 4, 4, 4, 3])), None, {"down"}),
        "k6 dropped iterations": (changed("fixed", summary=k6(dropped=7)), None, {"k6"}),
        "k6 left no summary": (changed("autoscaled", summary=None), None, {"k6"}),
        "D different after the fixed run": (changed("fixed", problems=["redis-cart was changed 1 times since it was created"]), None, {"scenario"}),
        "D different in more than frontend": (changed("autoscaled", problems=good["autoscaled"]["problems"] + ["cartservice was changed 1 times since it was created"]), None, {"scenario"}),
        "Argo CD sees more out of sync": (changed("autoscaled", out_of_sync=["Deployment/cartservice", "Deployment/frontend"]), None, {"scenario"}),
        "D not checked after the run": (changed("autoscaled", problems=None), None, {"scenario"}),
    }
    for case, (results, problem, expected) in cases.items():
        said = demo.judge(results, asked, problem)
        noes = {s["check"] for s in said if not s["ok"]}
        if noes != expected:
            wrong.append(f"autoscaling/demo.py, {case}: says no to {sorted(noes) or 'nothing'}, and has to say no to "
                         f"{sorted(expected) or 'nothing'}: {[s['said'] for s in said if s['check'] in noes ^ expected]}")
    # Per step: the pods, and the seconds until one more was ready, from the readings of each 5 s.
    found = demo.steps({"summary": k6(), "k6_start": 1000.0, "readings": rows([2, 2, 2, 2, 3, 3, 4, 4], start=1000.0)}, 20, 0)
    if [(s["most"], s["one_more"]) for s in found] != [(2, None), (4, 0)]:
        wrong.append(f"autoscaling/demo.py counts the pods of each step wrong: {found}")
    if wrong:
        raise Failed(*wrong)
    return f"{spec['minReplicas']} to {spec['maxReplicas']} pods of {target['name']}, of the {most} that its quota lets in; " \
           f"its judgement, in {len(cases)} runs"


def check_k6():
    """Each script of k6 loads: its syntax, what it imports and its options"""
    scripts = [p for folder in ("k6", "k6/lab", "e2e", "kind/load", "kind/watch") for p in REPO.glob(f"{folder}/*.js")]
    wrong = []
    for script in sorted(scripts):
        out = run("k6", "inspect", script)
        if out.returncode:
            wrong.append(f"{relative(script)}: {out.stderr.strip().splitlines()[0]}")
    if wrong:
        raise Failed(*wrong)
    return f"{len(scripts)} scripts"


def check_plans():
    """Each plan of the campaign can be read, with scenarios and faults that exist"""
    plans, wrong = sorted(REPO.glob("campaign/**/*.toml")), []
    for plan in plans:
        out = run("python3", REPO / "campaign/campaign.py", "plan", plan)
        if out.returncode:
            wrong.append(f"{relative(plan)}: {(out.stderr.strip() or out.stdout.strip()).splitlines()[-1]}")
        else:
            print(f"{relative(plan)}: {out.stdout.strip().splitlines()[-1]}")
    if wrong:
        raise Failed(*wrong)
    return f"{len(plans)} plans"


def judge_ci(written, services):
    """What the CI would let through, a line for each thing. written: each workflow as a dict, by its file. services: those
    that there are in src/."""
    jobs = written["ci.yaml"]["jobs"]
    last, each = jobs["ci"], jobs["services"]
    wrong = [f"ci.yaml: nobody waits for the job {job}: it has to be in the needs of ci, or it blocks nothing"
             for job in jobs if job != "ci" and job not in last["needs"]]
    wrong += [f"ci.yaml: the job {name} has continue-on-error, so it is given as passed whatever happens in it"
              for name, job in jobs.items() if job.get("continue-on-error")]
    if last.get("if") != "always()":
        wrong.append("ci.yaml: the job ci has to run always(): skipped, GitHub takes it as passed")
    if [s.get("with", {}).get("jobs") for s in last["steps"]] != ["${{ toJSON(needs) }}"]:
        wrong.append("ci.yaml: the job ci has to look at how every job of its needs ended, and only at that")
    # A workflow apart can't be waited for: the one here is inherited, and goes with what it checks.
    wrong += [f"{file} runs in the pull requests apart from ci, which can't wait for it: its jobs go in ci.yaml"
              for file, workflow in written.items() if file not in ("ci.yaml", "helm-chart-ci.yaml") and "pull_request" in workflow["on"]]
    # The stages that block: those of tests in every service, and that of data races in those in Go.
    blocks = {s["with"]["target"]: s.get("if", "") for s in each["steps"]
              if "target" in s.get("with", {}) and not s.get("continue-on-error")}
    for stage, only in {"test": "", "race": "matrix.language == 'go'"}.items():
        if blocks.get(stage) != only:
            wrong.append(f"ci.yaml: the stage {stage} has to run in {'the services in Go' if only else 'every service'}, and to block")
    matrix = {row["service"]: row for row in each["strategy"]["matrix"]["include"]}
    wrong += [f"src/{service} isn't in the matrix of ci.yaml: nobody checks it" for service in sorted(services - matrix.keys())]
    wrong += [f"ci.yaml: {service} is in the matrix, and it isn't in src/" for service in sorted(matrix.keys() - services)]
    wrong += [f"ci.yaml: {service} has go.mod, and its language isn't go: nobody looks for its data races"
              for service in sorted(services & matrix.keys())
              if (REPO / "src" / service / "go.mod").exists() and matrix[service]["language"] != "go"]
    return wrong


def step_of(written, stage):
    return next(s for s in written["ci.yaml"]["jobs"]["services"]["steps"] if s.get("with", {}).get("target") == stage)


# Ways of letting something through the CI, each with a word of what has to be said of it.
LOOSE = {
    "a job that nobody waits for": ("waits for the job x", lambda w, s: w["ci.yaml"]["jobs"].update(x={"steps": []})),
    "one of today's that nobody waits for": ("waits for the job shop", lambda w, s: w["ci.yaml"]["jobs"]["ci"]["needs"].remove("shop")),
    "a job that always passes": ("shop has continue-on-error", lambda w, s: w["ci.yaml"]["jobs"]["shop"].update({"continue-on-error": True})),
    "a last job that is skipped": ("always()", lambda w, s: w["ci.yaml"]["jobs"]["ci"].pop("if")),
    "a last job that looks at nothing": ("how every job", lambda w, s: w["ci.yaml"]["jobs"]["ci"]["steps"][0]["with"].update(jobs="{}")),
    "a workflow apart": ("x.yaml runs in the pull requests", lambda w, s: w.update({"x.yaml": {"on": {"pull_request": None}, "jobs": {}}})),
    "tests that only inform": ("the stage test", lambda w, s: step_of(w, "test").update({"continue-on-error": True})),
    "tests of some services": ("the stage test", lambda w, s: step_of(w, "test").update({"if": "matrix.language == 'go'"})),
    "data races that nobody looks for": ("the stage race", lambda w, s: w["ci.yaml"]["jobs"]["services"]["steps"].remove(step_of(w, "race"))),
    "a service that nobody put in the matrix": ("src/x isn't in the matrix", lambda w, s: s.add("x")),
    "a service that went out of the matrix": ("src/adservice isn't in the matrix", lambda w, s: w["ci.yaml"]["jobs"]["services"]["strategy"]["matrix"]["include"].pop(0)),
    "a service that isn't there any more": ("frontend is in the matrix", lambda w, s: s.remove("frontend")),
    "a service in Go that says it is in another language": ("frontend has go.mod", lambda w, s: next(
        r for r in w["ci.yaml"]["jobs"]["services"]["strategy"]["matrix"]["include"] if r["service"] == "frontend").update(language="node")),
}


def check_ci():
    """The CI itself: every service is in it, and what has to block a pull request blocks it"""
    written, services = dict(workflows()), {p.name for p in REPO.glob("src/*") if p.is_dir()}
    wrong = judge_ci(written, services)
    for what, (word, change) in LOOSE.items():
        w, s = copy.deepcopy(written), set(services)
        try:
            change(w, s)
        except (KeyError, IndexError, StopIteration, ValueError) as missing:
            wrong.append(f"{what}: it can't be tried, {missing!r} isn't there any more")
            continue
        if not any(word in said for said in judge_ci(w, s)):
            wrong.append(f"{what}: nobody notices")
    if wrong:
        raise Failed(*wrong)
    return f"{len(services)} services, and {len(LOOSE)} ways of letting something through, each one noticed"


def check_workflows():
    """The workflows of GitHub Actions, with the scripts that they have inside"""
    files = sorted(REPO.glob(".github/workflows/*.yaml"))
    out = run("actionlint", "-no-color", "-oneline", *files)
    wrong = (out.stdout or out.stderr).strip().replace(str(REPO) + "/", "").splitlines() if out.returncode else []
    # The name of a version is put on other code whenever its author wants, or whoever steals the account from them.
    wrong += [f"{relative(file)}: {action} isn't fixed by the SHA of its commit" for file in files
              for action in re.findall(r"^\s*(?:- )?uses:\s*(\S+)", file.read_text(), re.MULTILINE)
              if not action.startswith("./") and not re.search(r"@(sha256:)?[0-9a-f]{40,64}$", action)]
    # The images of the tools: those of the CI and the CD, of the pipeline of the experiment, and of the analysis.
    for dockerfile in ("ci/Dockerfile", "campaign/Dockerfile", "analysis/Dockerfile"):
        tools = (REPO / dockerfile).read_text()
        wrong += [f"{dockerfile}: {image} isn't fixed by its digest" for image in re.findall(r"^(?:FROM |COPY --from=)(\S+)", tools, re.MULTILINE)
                  if "@sha256:" not in image and not re.search(rf" AS {re.escape(image)}$", tools, re.MULTILINE)]
        wrong += [f"{dockerfile}: {url} is downloaded without the hash that it has to have" for flags, url in
                  re.findall(r"^ADD ((?:--\S+\s+(?:\\\n\s*)?)*)(https?://\S+)", tools, re.MULTILINE) if "--checksum=sha256:" not in flags]
    if wrong:
        raise Failed(*wrong)
    return f"{len(files)} workflows"


def check_scripts():
    """The shell scripts, and those in Python of the experiment: what would fail halfway through a run"""
    shell = sorted(REPO.glob("**/*.sh"))
    out = run("shellcheck", "--severity", "warning", "--format", "gcc", *shell)
    wrong = out.stdout.replace(str(REPO) + "/", "").strip().splitlines()
    python = sorted(p for p in REPO.glob("**/*.py") if "src" not in p.relative_to(REPO).parts)
    # Only what is wrong for sure: syntax, names that don't exist, imports that nobody uses.
    out = run("ruff", "check", "--no-cache", "--isolated", "--select", "E9,F", "--output-format", "concise", *python)
    if out.returncode:
        wrong += [line for line in (out.stdout or out.stderr).replace(str(REPO) + "/", "").splitlines() if ":" in line]
    if wrong:
        raise Failed(*wrong)
    return f"{len(shell)} in shell, {len(python)} in Python"


CHECKS = {key.removeprefix("check_"): value for key, value in globals().items() if key.startswith("check_")}


def escape(text):
    """A message as GitHub wants it in an annotation."""
    return text.replace("%", "%25").replace("\r", "").replace("\n", "%0A")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("checks", nargs="*", metavar="check", help=f"all by default: {', '.join(CHECKS)}")
    parser.add_argument("--summary", type=pathlib.Path, help="a file to add the table to: that of the summary of the run")
    args = parser.parse_args()
    if unknown := set(args.checks) - CHECKS.keys():
        parser.error(f"there is no check {', '.join(sorted(unknown))}; there are {', '.join(CHECKS)}")
    actions = "GITHUB_ACTIONS" in os.environ
    rows, failures = [], 0
    for key in args.checks or CHECKS:
        what, start = CHECKS[key].__doc__, time.monotonic()
        print(f"::group::{key}: {what}" if actions else f"\n== {key}: {what}")
        try:
            result, messages = CHECKS[key](), []
        except Failed as failure:
            result, messages = "", failure.messages
        print(*messages or [result], sep="\n")
        if actions:
            print("::endgroup::")
        print(f"{'FAILED' if messages else 'passed'}  {key} ({time.monotonic() - start:.0f} s)")
        failures += bool(messages)
        # GitHub shows ten errors for each step: the last one says how many more there are in the log.
        if actions and messages:
            shown = "\n".join(messages[:5]) + (f"\nand {len(messages) - 5} more, in the log" if messages[5:] else "")
            print(f"::error title=platform: {key}::{escape(shown)}")
        why = "<br>".join(m.replace("|", "\\|").replace("\n", " ")[:300] for m in messages[:5])
        rows.append(f"| {key} | {what} | {'❌ ' + why if messages else '✅ ' + result} |")
    if args.summary:
        with args.summary.open("a") as summary:
            summary.write("\n".join(["## The platform", "", "| Check | What it says | |", "|---|---|---|", *rows]) + "\n")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
