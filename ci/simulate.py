#!/usr/bin/env python3
"""The scripts of azure/ and terraform/ against an Azure, a GitHub and a Terraform that aren't there (fake_*.py): yes to what
was planned, and no to each thing that is different. And whether what is reserved fits in the machines of AKS.

    ci/run.sh simulate                # all of it; ci/run.sh runs it after check.sh
    ci/run.sh simulate capacity       # only this

Exit code: 1 if one didn't pass.
"""
import argparse
import contextlib
import copy
import functools
import io
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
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


class Failed(Exception):
    """What is wrong, a line for each thing."""

    def __init__(self, *messages):
        super().__init__("\n".join(messages))
        self.messages = messages


def run(*command, **kwargs):
    return subprocess.run([str(c) for c in command], capture_output=True, text=True, **kwargs)


def objects(text):
    """The objects of a YAML file, as dicts. kubectl is the YAML parser: taking off a label that isn't there changes
    nothing, and it writes them as JSON."""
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
    """What several checks need, done once. If it fails, the first one says why, and the others that they haven't looked."""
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
    """Every folder of Kustomize, with what it renders. A Component only renders inside of something else."""
    rendered, wrong = {}, []
    for path in sorted(REPO.glob("**/kustomization.yaml")):
        if "kind: Component" in path.read_text():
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
    """The applications of Argo CD, in kind or in AKS."""
    found = []
    for path in sorted(REPO.glob("argocd/*.yaml")):
        found += objects(path.read_text())
    for chart in ("tools", "scenarios"):
        # In AKS there is a public entrance only with a production (ADR 0030).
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
        # Into a folder of its own first, so that a download cut halfway doesn't stay in the cache.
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
    """What a folder of somebody else's repository gives at a tag, as Argo CD renders it, or from the cache."""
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
    """What each chart gives with the values of this repository, as Argo CD renders it, in kind or in AKS; and Argo CD
    itself."""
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
                found[who] = (chart, who, spec["destination"]["namespace"],
                              values, spec.get("ignoreDifferences", []))
            elif source["repoURL"] == OURS and (REPO / source.get("path", "") / "Chart.yaml").exists() and "valuesObject" in helm:
                # A chart of this repository with values of its application (the entrance): packed, as the others.
                folder = WORK / "local" / ("aks" if aks else "kind")
                folder.mkdir(parents=True, exist_ok=True)
                packed = run("helm", "package", REPO / source["path"], "--destination", folder)
                if packed.returncode:
                    raise Failed(f"{who}: {source['path']} can't be packed: {packed.stderr.strip()}")
                values = folder / f"{who}-values.yaml"
                values.write_text(json.dumps(helm["valuesObject"]))
                found[who] = (next(folder.glob(f"{pathlib.Path(source['path']).name}-*.tgz")), who,
                              spec["destination"]["namespace"], [values], spec.get("ignoreDifferences", []))
            elif source["repoURL"] != OURS and "path" in source:
                rendered[who] = (remote(source["repoURL"], source["path"], source["targetRevision"]), None, None, None, [], None)
    version = re.search(r"^ARGOCD_VERSION=(\S+)", (REPO / "kind/up.sh").read_text(), re.M)
    if not version:
        raise Failed("kind/up.sh no longer says the version of the chart of Argo CD")
    if (terraform := re.search(r'version\s+= "([^"]+)" # as in kind',
                               (REPO / "terraform/modules/argocd/main.tf").read_text())) is None or terraform[1] != version[1]:
        raise Failed(f"Argo CD: kind/up.sh installs the chart {version[1]}, and terraform/modules/argocd another one")
    chart = pull("https://argoproj.github.io/argo-helm", "argo-cd", version[1])
    found["argocd"] = (chart, "argocd", "argocd", [REPO / "values/argocd-values.yaml"], None)
    return {app: (template(*how[:4]), *how) for app, how in found.items()} | rendered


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
    """What each folder of terraform/ would create, as the first of its tests plans it, and what is wrong with them."""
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


# The role that somebody else can be given, by the number that Azure has for it.
ROLES = {"4d97b98b-1d4f-4787-a291-c67834d212e7": "Network Contributor"}


@once
def bootstrapped():
    """An Azure that isn't there (fake_azure.py), after running terraform/bootstrap.sh in it twice."""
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


# What can be different in GitHub and Azure (fake_infra.py), the question of azure/infra.py that has to notice it, and a word
# of why.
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


# What the pipeline of the infrastructure may find when it creates and destroys (ADR 0031): how the Terraform and the Azure that
# aren't there change before; the runs, one after another (then is a change between two of them); how many things each state has
# at the end; and words that it has to say.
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
    "no list of scenarios": ("room", "no application scenarios", lambda w, c: c.apps.pop("scenarios"), []),
    "the tools not ready": ("room", "the application tools isn't ready", lambda w, c: c.apps["tools"]["status"]["health"].update(status="Progressing"), []),
    "a list from before the staging": ("room", "no staging", lambda w, c: c.apps.pop("boutique-staging"), []),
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
    # Anything else than what it may write is refused before it gets to the cluster.
    try:
        staging.Cluster("http://nowhere").call("DELETE", "/api/v1/namespaces/boutique-c")
        wrong.append("azure/staging.py would delete another namespace")
    except SystemExit:
        pass
    if wrong:
        raise Failed(*wrong)
    return f"5 steps, and {len(STAGED)} things that are different, each one noticed, and the staging taken down whenever it went up"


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
    reading = ("cluster", "machines", "names", "cilium", "reserved", "pending", "disk")
    for what, (which, word, change, *means) in {"as it was planned": (None, "", lambda c: None), **DIFFERENT}.items():
        aks = fake_aks.Cluster(plan, capacity, f"v{KUBERNETES}")
        change(aks)
        check.get, check.kubectl, session = aks.get, aks.kubectl, check.Session("aks", "ci")
        session.capacity = aks.listed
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
    """A Terraform (fake_terraform.py) and an Azure (fake_azure.py) that aren't there, in a folder, as the first session found
    them and then changed. The env that takes the scripts to them, and their two files."""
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
# code, and what it writes.
CLUSTER = {"type": "Microsoft.ContainerService/managedClusters", "name": "boutique", "resourceGroup": "boutique-cluster"}
NETS = {
    "as it was armed": (lambda t, a: None, 0, "Azure says that nothing is left"),
    "a cluster that fails twice": (lambda t, a: t.update(fails={"cluster": 2}), 0, "cluster, try 3 of 3: destroyed"),
    "a cluster that doesn't go": (lambda t, a: t.update(fails={"cluster": 3}), 1, "SOMETHING MAY BE LEFT (cluster)"),
    "an Azure that doesn't let it in": (lambda t, a: a.update(without=["all"]), 1, "NOBODY COULD GET IN"),
    "a cluster that Terraform doesn't know of": (lambda t, a: a.update(left=[CLUSTER]), 1, "STILL THERE"),
}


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

    def goes_off(what, change):
        where = WORK / "net" / re.sub(r"\W+", "-", what)
        env, (memory, _) = pretend(where, lambda t, a: [full(t, a), change(t, a)])
        with unittest.mock.patch.multiple(net, BACKEND=where / "state.tfbackend", ASK=["--wait", "0", "--name", "ci-never"]), \
                unittest.mock.patch.dict(os.environ, env, clear=True), unittest.mock.patch("time.sleep"), contextlib.redirect_stdout(io.StringIO()):
            code = net.fire()
        remembered, log = json.loads(memory.read_text()), (where / "home/.local/state/boutique-net/log").read_text()
        return code, log, list(dict.fromkeys(f for f, command in remembered.get("ran", []) if command.startswith("destroy"))), remembered

    for what, (change, expected, word) in NETS.items():
        code, log, destroyed, remembered = goes_off(what, change)
        if code != expected:
            wrong.append(f"{what}: it ends with {code}, and not {expected}: {log.strip().splitlines()[-1]}")
        if word not in log:
            wrong.append(f"{what}: it doesn't write «{word}»: {log.strip().splitlines()[-1]}")
        if "00000000-" in log:
            wrong.append(f"{what}: its log says whose the account is")
        if touched := {f for f, _ in remembered.get("ran", []) if f in decided["never"]}:
            wrong.append(f"{what}: it touches {', '.join(sorted(touched))}, which it never should")
        expected = [] if "let it in" in what else decided["destroys"]
        if destroyed != expected:
            wrong.append(f"{what}: it destroys {', then '.join(destroyed) or 'nothing'}, and it has to be {', then '.join(expected) or 'nothing'}")
        if code == 0 and (kept := [f for f in decided["destroys"] if remembered["state"].get(f)] + [f for f in decided["never"] if not remembered["state"].get(f)]):
            wrong.append(f"{what}: it says that it has run, and the states of {', '.join(kept)} aren't as they should")
    if set(session.FOLDERS) - set(decided["never"]) != set(net.ORDER):
        wrong.append(f"The net knows {', '.join(net.ORDER)}, and a session creates in {', '.join(sorted(set(session.FOLDERS) - set(decided['never'])))}")
    if wrong:
        raise Failed(*wrong)
    return f"{' then '.join(decided['destroys'])}, then Azure; and {len(NETS) - 1} things that it may find"


@once
def questions():
    """azure/check.py, whose count of what a pod reserves the CI uses too."""
    sys.path[:0] = [str(HERE), str(REPO / "azure")]
    import check
    return check


def reserved(spec, given=None, proxy=None):
    """What the scheduler counts for a pod, in millicores and MiB, with what the LimitRange gives (given) and the proxy of
    Istio."""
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
    proxy = to_dict((REPO / "values/istiod-values.yaml").read_text())["global"]["proxy"]["resources"]["requests"]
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
    # E3, next to each scenario, one part at a time: the neighbor, on the machine of a frontend, or the three pods of the
    # intruder, together.
    e3 = {"the noisy neighbor": objects((REPO / "isolation/e3-neighbor.yaml").read_text()),
          "the intruder": objects((REPO / "isolation/e3-intruder.yaml").read_text())}
    used = lambda machine: sum(r[0] for r in machine.values())
    fullest = {"carga": ("", inside["carga"])}
    def placed(machines, scenario):
        """The pods of a scenario on its two machines: the pairs, one on each; the others, where there is more room."""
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
    # The staging of the CD, next to the production, A or C, and never with E3.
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
            print(f"::error title=simulate: {key}::{escape(shown)}")
        why = "<br>".join(m.replace("|", "\\|").replace("\n", " ")[:300] for m in messages[:5])
        rows.append(f"| {key} | {what} | {'❌ ' + why if messages else '✅ ' + result} |")
    if args.summary:
        with args.summary.open("a") as summary:
            summary.write("\n".join(["## The simulations", "", "| Check | What it says | |", "|---|---|---|", *rows]) + "\n")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
