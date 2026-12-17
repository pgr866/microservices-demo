#!/usr/bin/env python3
"""Ask a cluster everything that has to be true before the campaign is measured on it, and write down what it answers.

It is for the day when the cluster of AKS is on, at 0.40 € an hour, and it is rehearsed in kind: the same questions, one
after another, with what is different there in a file of each cluster (aks.toml, kind.toml). Almost nothing is done
here: who deploys, breaks and measures are the scripts of the experiment (argocd/, k6/, chaos/, isolation/, campaign/).
This one puts them in order and judges what they say.

    python3 azure/check.py list                       # the questions, in order, how long each takes and what a «no» means
    python3 azure/check.py aks                        # all of them, ~30 min
    python3 azure/check.py aks breaker                # only this one (several); what it needs from the others, it does
    python3 azure/check.py compare one.json other.json      # what changed between two sessions

Each answer is one of three:

    yes             it was looked at, and it is so. It says what was looked at
    no              it isn't. It says what happens, what to do, and whether something has to be done again
    not looked at   nobody knows: what it needs said no, or the question broke. It is never a yes

A «no» doesn't stop the others, but for those that it leaves without sense. The cluster is the one that is named, and it
isn't taken from kubectl: this process and all that it starts have a kubeconfig of their own, with that cluster and no
other, so that changing the context in another terminal changes nothing here.

The answers go to azure/answers/<cluster>-<date>.json, with the versions of everything, and without any identifier of the
account, since the repository is public; what each run left, to results/azure/. A question that is asked again the same
day takes the place of its answer before, which is kept too. Nothing of this stays in the cluster, however it ends.

Exit code: 0 if every answer is yes; 1 if one isn't; 2 if it couldn't begin. Only the standard library of Python, with
kubectl, and from a checkout at the commit that Argo CD reads.
"""
import argparse
import atexit
import base64
import collections
import datetime
import fcntl
import functools
import json
import os
import pathlib
import re
import signal
import socket
import ssl
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import tomllib
import traceback

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
for folder in ("argocd", "campaign", "chaos", "isolation", "k6", "observability"):
    sys.path.insert(0, str(ROOT / folder))
import campaign  # noqa: E402
import e3  # noqa: E402
import export  # noqa: E402
import mttr  # noqa: E402
import scenario  # noqa: E402
from inject import get, iso, kubectl, poll, ready, restarts, when  # noqa: E402
from public import public  # noqa: E402

# What a «no» means.
REDO = "SOMETHING HAS TO BE DONE AGAIN"
MEND = "it is put right from here"
NOTE = "it is only written down"

APPS_TIMEOUT = 900      # s for Argo CD to bring every tool: ~5 min in AKS, where each image is downloaded
STUCK = 300             # s without anything changing in what is missing
QUIET = 900             # s that everything has to stay as git says
DNS_TIMEOUT = 180       # s for the pod that asks the DNS, its image included
E2E_TIMEOUT = 240       # s for the tests of the shop: ~30 in kind
SETTLE = 120            # s for a pod to be ready, or for Prometheus to have read once whoever has just started
MARGIN = 600            # s past its length after which a run is stuck
NOTICED = 1.5           # times slower the slowest pages have to be for the neighbor to have been noticed. In kind, 1.0 with its
                        # limit and from 3.9 to 8.5 without it (AGENTS.md, H3)
SAVED = 0.5             # the most purchases that may fail while a replica doesn't answer, with the circuit breaker. In kind, 8 to
                        # 18 of every 100 with it, and 81 to 88 without it (ADR 0007)
OURS = re.compile(r"argocd|boutique.*|cert-manager|chaos-mesh|default|entrance|istio-system|k6|kyverno|monitoring")       # namespaces; the others, of who runs the cluster
COPIES = 6              # pod-kills of the catalog, to see how often the new pod waits seconds for the signature (ADR 0029)
APART = 75              # s from one to the next: each one alone in what Prometheus reads, 15 s apart
PAID = 1.0              # s of Kyverno with a pod that are the signature checked again, and not remembered: ~2 ms otherwise
ENTRANCE_TIMEOUT = 600  # s for the address, the name and the certificate: Let's Encrypt asks through the entrance itself
PRODUCTION = "c"        # the scenario that plays production in the second session (ADR 0029)

# The load of these runs: half of that of kind, since the limits of the shop aren't sized for these machines yet, and what
# is asked is whether things work, not how much. Their numbers aren't results of the experiment.
LOAD = {"RATE": "10", "WITNESS_RATE": "2", "WARMUP": "30s", "FAULT_AT": "1m"}
# Each run, with its scenario, what is done to it, and how long it is measured: the minute before, and what it takes.
RUNS = {
    "intruder": ("d", "isolation/e3-intruder.yaml", "0s"),
    "gray": ("d", "chaos/e2b-gray.yaml", "3m30s"),
    "kill": ("d", "chaos/e2-pod-kill.yaml", "2m"),
    "neighbor": ("d", "isolation/e3-neighbor.yaml", "3m30s"),
    "neighbor-a": ("a", "isolation/e3-neighbor.yaml", "3m30s"),
}


class No(Exception):
    """It was looked at, and it isn't so: what happens, what to do, what it means, and whether those that need it have lost
    their sense."""

    def __init__(self, why, do, means=MEND, stops=True):
        super().__init__(why)
        self.why, self.do, self.means, self.stops = why, do, means, stops and means != NOTE


class NotLooked(Exception):
    """Nobody knows."""


Check = collections.namedtuple("Check", "name question minutes means needs ask")
CHECKS = {}


def asks(name, question, minutes, means, needs=()):
    """A question: its name, how long it takes, the worst that its «no» can mean, and those without which it has no sense."""
    def add(ask):
        CHECKS[name] = Check(name, question, minutes, means, needs, ask)
        return ask
    return add


# The session

def stop(why):
    """It couldn't begin: nothing has been asked."""
    print(why, file=sys.stderr)
    sys.exit(2)


def only(context):
    """kubectl, here and in everything that is started from here, with this cluster and no other."""
    done = subprocess.run(["kubectl", "config", "view", "--raw", "--flatten", "--minify", "--context", context],
                          capture_output=True, text=True)
    if done.returncode:
        stop(f"kubectl doesn't know the context {context}: {done.stderr.strip()} (for AKS, terraform/README.md, step 4)")
    handle, path = tempfile.mkstemp(prefix="kubeconfig-")
    os.write(handle, done.stdout.encode())
    os.close(handle)
    atexit.register(lambda: pathlib.Path(path).unlink(missing_ok=True))
    os.environ["KUBECONFIG"] = path


def say(text):
    print(f"{datetime.datetime.now():%H:%M:%S}  {public(text)}", flush=True)


class Session:
    """What is asked, what has been answered, and what there is in the cluster because of it."""

    def __init__(self, cluster, name):
        self.cluster, self.plan = cluster, tomllib.loads((HERE / f"{cluster}.toml").read_text())
        self.capacity = self.plan.get("capacity") or tomllib.loads((ROOT / "ci/capacity.toml").read_text())
        self.file, self.out = HERE / "answers" / f"{name}.json", ROOT / "results/azure" / name
        self.record = json.loads(self.file.read_text()) if self.file.exists() else {
            "cluster": cluster, "begun": iso(time.time()), "facts": {}, "answers": {}}
        self.scenario, self.dirty, self.runs, self.pulling, self.producing = None, False, {}, None, None

    @functools.cached_property
    def head(self):
        """The commit of this checkout, which has to be the one that Argo CD reads."""
        out = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        self.record["commit"] = out
        return out

    def fact(self, name, value):
        self.record["facts"][name] = value

    def save(self):
        self.file.parent.mkdir(exist_ok=True)
        self.file.write_text(json.dumps(public(self.record), indent=1, sort_keys=True) + "\n")

    def machines(self):
        """Those that aren't the control plane, which in AKS isn't seen, by pool."""
        found = collections.defaultdict(list)
        for node in get("nodes")["items"]:
            if "node-role.kubernetes.io/control-plane" not in node["metadata"]["labels"]:
                found[node["metadata"]["labels"].get("pool", "no pool")].append(node)
        return found

    def pull(self):
        """Every image on every machine that needs it, while other things are waited for."""
        faults = {name: {"scenarios": [which], "fault": fault} for name, (which, fault, _) in RUNS.items()}
        self.pulling = {"since": time.time()}

        def work():
            try:
                campaign.images({"experiments": faults}, self.plan["components"])
            except BaseException as error:
                self.pulling["error"] = error
            self.pulling["seconds"] = round(time.time() - self.pulling["since"])

        self.pulling["thread"] = threading.Thread(target=work, daemon=True)
        self.pulling["thread"].start()

    def shop(self, which):
        """The scenario that a question needs, and no other: on the machines of the shop only one D fits."""
        if self.scenario == which and not self.dirty:
            return None
        if self.scenario is None or self.dirty:
            campaign.clean()        # also an experiment that Chaos Mesh can't undo, which would stop the runs after it
            self.dirty = False
        else:
            self.down()
        began = time.time()
        self.scenario = which
        scenario.up(f"boutique-{which}")
        return round(time.time() - began)

    def down(self):
        if self.scenario:
            scenario.down(f"boutique-{self.scenario}")
            self.scenario = None

    def produce(self, which):
        """The scenario that plays production, or none, as a session gives it (argocd/session.sh): Argo CD deploys it by
        itself, and the entrance goes to it. Next to it only the staging, and nothing that is measured."""
        if self.producing == which:
            return None
        if which:
            self.down()
        began = time.time()
        done = subprocess.run([str(ROOT / "argocd/session.sh"), "production", f"boutique-{which}" if which else "none"],
                              capture_output=True, text=True)
        if done.returncode:
            raise No(f"argocd/session.sh production says: {(done.stderr or done.stdout).strip()[-400:]}", "kubectl get applications -n argocd says what it waits for")
        self.producing = which
        return round(time.time() - began)

    def run(self, name):
        """A run of the experiment, once: its files, and what its own scripts say is wrong with it."""
        if name in self.runs:
            return self.runs[name]
        which, fault, length = RUNS[name]
        self.shop(which)
        where = self.out / name
        lasts = 80 if "intruder" in fault else campaign.seconds(LOAD["WARMUP"]) + campaign.seconds(length) + 15
        say(f"a run: {fault} on scenario {which.upper()}, {lasts / 60:.0f} min")
        env = {k: v for k, v in os.environ.items() if k not in ("RATES", "STEP", "STOP", "MAX_VUS", "CPU")}
        env |= LOAD | {"DURATION": length, "FAULT": fault, "OUT": str(self.out)}
        self.out.mkdir(parents=True, exist_ok=True)
        began = time.time()
        with (self.out / f"{name}.txt").open("w") as log:
            child = subprocess.Popen([str(ROOT / "k6/run.sh"), f"boutique-{which}", name], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, env=env)
            try:
                code = child.wait(timeout=lasts + MARGIN)
            except BaseException as error:
                child.terminate()
                child.wait(timeout=180)
                if not isinstance(error, subprocess.TimeoutExpired):
                    raise
                code = 1
                log.write(f"check: NOT VALID: still running {MARGIN} s after its length\n")
        read = lambda file: json.loads((where / file).read_text()) if (where / file).exists() else {}
        text = (self.out / f"{name}.txt").read_text()
        wrong = list(dict.fromkeys(line.split("NOT VALID: ", 1)[1] for line in text.splitlines() if "NOT VALID: " in line))
        if code and not wrong:
            wrong = [(text.strip().splitlines() or ["k6/run.sh said nothing"])[-1]]
        run = {"wrong": wrong if code else [], "fault": read("fault.json"), "cost": read("mttr.json") or read("slowdown.json"),
               "described": read("run.json"), "began": began, "ended": time.time(), "log": f"results/azure/{self.out.name}/{name}.txt"}
        # What Prometheus has of them is asked for at the end, and maybe alone.
        self.record.setdefault("runs", {})[name] = {"scenario": which, "began": began, "ended": run["ended"], "valid": not run["wrong"],
                                                    "fault": run["fault"].get("start")}
        # What it left may be anything: the next one gets a scenario of its own.
        self.dirty = bool(run["wrong"])
        self.runs[name] = run
        return run

    def ask(self, expression, at=None):
        """A query of Prometheus: each series with its labels, and its value."""
        with campaign.prometheus() as url:
            return [(r["metric"], float(r["value"][1])) for r in mttr.prometheus(url, expression, at or time.time())]

    def clean(self):
        """Nothing of this stays in the cluster, however it ends: what does, if anything."""
        mine, wrong = ["daemonset/images-app", "daemonset/images-carga", "pod/check-dns"], []
        kubectl("delete", *mine, "-n", "default", "--ignore-not-found", check=False)
        if self.producing:
            try:
                self.produce(None)
            except No as no:
                wrong.append(no.why)
        if self.scenario:
            try:
                campaign.clean()
                self.scenario = None
            except (RuntimeError, scenario.Problem) as error:
                wrong = [str(error)]
        left = wrong + kubectl("get", *mine, "-n", "default", "--ignore-not-found", "-o", "name", check=False).split()
        left += kubectl("get", "jobs", "-n", "k6", "--ignore-not-found", "-o", "name", check=False).split()
        left += [f"production: {p}" for p in [scenario.production()] if p]
        return left + [n for n in kubectl("get", "namespaces", "-o", "name", check=False).split() if "/boutique-" in n]


# The questions. First those that only read and would leave the others without sense; then, what takes a while on its own;
# and last, what has to be provoked to be known.

def version(image):
    """The tag of an image, without its registry nor its digest."""
    return image.split("@")[0].rsplit(":", 1)[-1]


def owner(pod):
    """Who created a pod: its DaemonSet, or the Deployment of its ReplicaSet."""
    who = (pod["metadata"].get("ownerReferences") or [{"kind": "Pod", "name": pod["metadata"]["name"]}])[0]
    return who["name"].rsplit("-", 1)[0] if who["kind"] == "ReplicaSet" else who["name"]


def alias(node):
    return public(node["metadata"]["name"])


def listed(things, most=4):
    things = [textwrap.shorten(str(thing), 250, placeholder="...") for thing in things]
    return "; ".join(things[:most]) + (f"; and {len(things) - most} more" if len(things) > most else "")


@asks("cluster", "It is the cluster that was asked for, and it lets us in", 0.1, MEND)
def cluster(s):
    try:
        nodes = get("nodes")["items"]
    except RuntimeError as error:
        raise No(str(error), "If it isn't there (no such host, connection refused), it is off or destroyed. If it says Forbidden, a permission that has just been "
                 "given takes up to 10 min, and terraform/bootstrap.sh gives it. If it asks to sign in, az login (terraform/README.md, step 1)") from None
    of = {n["spec"].get("providerID", "nobody").split(":")[0] for n in nodes}
    if of != {s.plan["provider"]}:
        raise No(f"the machines behind {s.plan['context']} are of {', '.join(sorted(of)) or 'nobody'}, and not of {s.plan['provider']}",
                 "The context points to another cluster, and nothing else has been asked to it. Get the credentials again (terraform/README.md, step 4)")
    return f"{len(nodes)} machines of {s.plan['provider']}"


@asks("machines", "The version and the machines are those that were asked for", 0.1, MEND, ["cluster"])
def machines(s):
    wanted = "v" + re.search(r"kindest/node:v([\d.]+)", (ROOT / "kind/cluster.yaml").read_text())[1]
    server = json.loads(kubectl("version", "-o", "json"))["serverVersion"]["gitVersion"]
    s.fact("kubernetes", server)
    wrong = [] if server == wanted else [f"Kubernetes is {server}, and not {wanted}"]
    found, zones, described = s.machines(), set(), {}
    for pool in sorted(found.keys() | s.plan["pools"].keys()):
        nodes, plan = found.get(pool, []), s.plan["pools"].get(pool, {"machines": 0})
        if len(nodes) != plan["machines"]:
            wrong.append(f"{len(nodes)} machines in the pool {pool}, and not {plan['machines']}")
        for node in nodes:
            labels, info = node["metadata"]["labels"], node["status"]["nodeInfo"]
            zones.add(labels.get("topology.kubernetes.io/zone", "none"))
            taint = ",".join(f"{t['key']}={t.get('value', '')}:{t['effect']}" for t in node["spec"].get("taints", []))
            size = labels.get("node.kubernetes.io/instance-type")
            if not ready(node):
                wrong.append(f"{alias(node)} isn't ready")
            if "taint" in plan and taint != plan["taint"]:
                wrong.append(f"{alias(node)} has the taint «{taint}», and not «{plan['taint']}»")
            if size != plan.get("size"):
                wrong.append(f"{alias(node)} is a {size}, and not a {plan.get('size')}")
            if info["kubeletVersion"] != server:
                wrong.append(f"{alias(node)} has the version {info['kubeletVersion']}")
            # The system of the machines can't be chosen in AKS: it is the newest of that day.
            described[alias(node)] = {"pool": pool, "size": size, "system": info["osImage"], "kernel": info["kernelVersion"],
                                      "containerd": info["containerRuntimeVersion"],
                                      "image": labels.get("kubernetes.azure.com/node-image-version")}
    s.fact("machines", described)
    s.fact("zones", sorted(zones))
    if len(zones) > 1:
        wrong.append(f"the machines are in {len(zones)} zones: {', '.join(sorted(zones))}")
    if wrong:
        raise No("; ".join(wrong), "It isn't what was planned: destroy it, and look at terraform/cluster before creating it again")
    systems = sorted({m["image"] or m["system"] for m in described.values()})
    return f"{server}, {len(described)} machines, in the zone {', '.join(zones)}; their system, {', '.join(systems)}"


@asks("names", "What our files look for by a name that isn't ours is there, with that name", 0.1, MEND, ["cluster"])
def names(s):
    # A monitor, a NetworkPolicy or a script that look for a label or a port that nobody has find nothing, and say nothing.
    wrong, looked, system = [], [], get("pods", "-n", "kube-system")["items"]
    with_label = lambda k, v: [p for p in system if p["metadata"]["labels"].get(k) == v and ready(p)]
    everywhere = len(get("nodes")["items"])

    monitor = re.search(r"name: cilium-agent\n.*?matchLabels:\n\s+(\S+): (\S+)\n.*?- port: (\S+)",
                        (ROOT / "observability/monitors.yaml").read_text(), re.DOTALL)
    key, value, port = monitor.groups()
    agents = with_label(key, value)
    if len(agents) != everywhere:
        others = sorted({f"{owner(p)} ({', '.join(f'{k}: {v}' for k, v in p['metadata']['labels'].items())})" for p in system if "cilium" in owner(p)})
        wrong.append((f"the agent of Cilium: {len(agents)} pods with {key}: {value} in {everywhere} machines. There is "
                      f"{listed(others) or 'nothing called cilium'}", "observability/monitors.yaml and isolation/e3.py"))
    for agent in agents[:1]:
        ports = {p.get("name"): p["containerPort"] for c in agent["spec"]["containers"] for p in c.get("ports", [])}
        if port not in ports:
            wrong.append((f"the port of its metrics: none called {port}, but {ports}. Prometheus would read nothing, without an error",
                          "observability/monitors.yaml"))
    number = re.search(r":(\d+)/proxy/metrics", (ROOT / "isolation/e3.py").read_text())[1]
    silent = []
    for agent in agents:
        # Through the API server, as isolation/e3.py does: without its counters, nobody says who stopped the intruder.
        answer = kubectl("get", "--raw", f"/api/v1/namespaces/kube-system/pods/{agent['metadata']['name']}:{number}/proxy/metrics", check=False)
        if not re.search(r"^cilium_(drop|forward)_count_total", answer, re.MULTILINE):
            silent.append(public(agent["spec"]["nodeName"]))
    if silent:
        wrong.append((f"the counters of Cilium: those of {', '.join(silent)} don't come through the API server on {number}", "isolation/e3.py"))
    looked.append(f"{len(agents)} agents of Cilium, with their counters")

    policies = ["kustomize/components/security/netpol-shop.yaml"]
    key, value = re.search(r"namespace[^\n]*\n[^\n]*\n\s+kubernetes.io/metadata.name: kube-system\n\s+podSelector:\n\s+matchLabels:\n\s+(\S+): (\S+)",
                           (ROOT / policies[0]).read_text()).groups()
    if not (servers := with_label(key, value)):
        wrong.append((f"the DNS: no pod ready with {key}: {value}, which is who the NetworkPolicies let the shop ask", ", ".join(policies)))
    looked.append(f"{len(servers)} pods of the DNS")

    labels = {"component": "apiserver", "provider": "kubernetes"}       # the chart of Prometheus
    service = get("service", "kubernetes", "-n", "default")
    if not labels.items() <= service["metadata"].get("labels", {}).items() or "https" not in [p.get("name") for p in service["spec"]["ports"]]:
        wrong.append((f"the Service of the API server: it has {service['metadata'].get('labels')}", "kind/prometheus-values.yaml, kubeApiServer"))
    runtimes = {n["status"]["nodeInfo"]["containerRuntimeVersion"].split(":")[0] for n in get("nodes")["items"]}
    if runtimes != {"containerd"}:
        wrong.append((f"who runs the containers: {', '.join(runtimes)}, and Chaos Mesh asks containerd", "kind/chaos-mesh-values.yaml"))
    looked.append("the Service of the API server and containerd")
    if wrong:
        raise No("; ".join(w for w, _ in wrong), f"Write the name that there is in {', '.join(dict.fromkeys(f for _, f in wrong))}, push it, and "
                 "ask again: names, sources, intruder")
    return ", ".join(looked)


# What Istio needs of Cilium (kind/cilium-values.yaml), which in AKS is as Microsoft has it and can't be changed.
CILIUM = {
    "kube-proxy-replacement": ("true", "it takes the place of kube-proxy, as in kind"),
    "bpf-lb-sock-hostns-only": ("true", "otherwise it would choose the pod before the proxy sees the call"),
    "cni-exclusive": ("false", "otherwise it would take out what Istio adds to the network of each pod, and no call would go through its proxy"),
    "enable-k8s-networkpolicy": ("true", "otherwise the NetworkPolicies would stop nobody"),
    "enable-policy": ("default", "otherwise what no policy speaks of would be closed, or nothing would"),
}


@asks("cilium", "Cilium is the version of kind, with what Istio needs of it", 0.1, REDO, ["cluster"])
def cilium(s):
    settings = get("configmap", "cilium-config", "-n", "kube-system")["data"]
    images = {c["image"] for p in get("pods", "-n", "kube-system", "-l", "k8s-app=cilium")["items"] for c in p["spec"]["containers"]
              if c["name"] == "cilium-agent"}
    found = ", ".join(sorted(map(version, images))) or "unknown"
    s.fact("cilium", found)
    s.fact("cilium-config", settings)
    wrong = [f"{k} is {settings.get(k)!r}, and not {v!r}: {why}" for k, (v, why) in CILIUM.items() if settings.get(k) != v]
    if wrong:
        raise No("; ".join(wrong), "It can't be changed in AKS. Go on: mesh, breaker and intruder say whether it matters. If they say no too, "
                 "this is why, and the way out is the plan B, the Istio that AKS offers (AGENTS.md, Task 4)", REDO)
    ours = re.search(r"CILIUM_VERSION=(\d+\.\d+)", (ROOT / "kind/up.sh").read_text())[1]
    if not re.match(rf"v?{re.escape(ours)}\.", found):
        raise No(f"Cilium is {found}, and kind has {ours}", "Nothing today: what was seen in kind may not be so here, and the rest of the "
                 "questions say it. Then, kind goes to that version (ADR 0001)", NOTE)
    return f"{found}, with the {len(CILIUM)} settings that matter as in kind"


def lookup(pod, name, server):
    """Whether a server of the DNS knows a name, from inside a pod."""
    done = subprocess.run(["kubectl", "exec", pod, "-n", "default", "--", "timeout", "5", "nslookup", name, server], capture_output=True, text=True)
    return done.returncode == 0


@asks("dns", "A pod finds names, inside and outside, with each replica of the DNS", 0.3, MEND, ["cluster"])
def dns(s):
    service = get("service", "kube-dns", "-n", "kube-system")["spec"]["clusterIP"]
    servers = {p["status"]["podIP"]: p["spec"]["nodeName"] for p in get("pods", "-n", "kube-system", "-l", "k8s-app=kube-dns")["items"] if ready(p)}
    s.fact("dns", {"replicas": len(servers), "machines": sorted(set(servers.values()))})
    # From a machine of the shop, which is who asks. The image is that of Redis, which has nslookup and is needed there anyway.
    image = re.search(r"image: (redis:\S+)", (ROOT / "isolation/e3-intruder.yaml").read_text())[1]
    pod = {"apiVersion": "v1", "kind": "Pod", "metadata": {"name": "check-dns", "namespace": "default", "labels": {"azure-check": "dns"}},
           "spec": {"nodeSelector": {"pool": "app"}, "tolerations": [{"key": "pool", "value": "app", "effect": "NoSchedule"}], "restartPolicy": "Never",
                    "activeDeadlineSeconds": 600, "terminationGracePeriodSeconds": 0, "automountServiceAccountToken": False,
                    "containers": [{"name": "ask", "image": image, "command": ["sleep", "600"]}]}}
    subprocess.run(["kubectl", "create", "-f", "-"], input=json.dumps(pod), capture_output=True, text=True, check=True)
    try:
        if not poll(time.time() + DNS_TIMEOUT, lambda: ready(get("pod", "check-dns", "-n", "default")), every=1):
            raise NotLooked(f"the pod that asks isn't running: {e3.why_not(get('pod', 'check-dns', '-n', 'default'))}")
        told = re.findall(r"^nameserver (\S+)", kubectl("exec", "check-dns", "-n", "default", "--", "cat", "/etc/resolv.conf"), re.MULTILINE)
        inside, outside = "kubernetes.default.svc.cluster.local", "github.com"
        fails = [f"{server} doesn't know {name}" for server in [service, *sorted(servers)] for name in (inside, outside)
                 if not lookup("check-dns", name, server)]
    finally:
        kubectl("delete", "pod", "check-dns", "-n", "default", "--ignore-not-found", "--wait=false", check=False)
    if not servers:
        raise No(f"no replica of the DNS is ready, and {service} answers nobody", "Nothing finds anything: neither Argo CD finds git, nor the "
                 "shop its services. kubectl describe pods -n kube-system -l k8s-app=kube-dns says why. If they are Azure's, and it isn't over in "
                 "5 min, destroy it and create it again")
    if fails:
        raise No(listed(fails), "If it is only the names outside, the machines have no way out to the internet. If it is only one replica, delete "
                 "its pod. Ask again", stops=any(f.startswith(service) for f in fails))
    if told != [service]:
        raise No(f"the pods ask {', '.join(told)}, and not {service}, the DNS that the NetworkPolicies let them ask",
                 "Azure has put a DNS in each machine (LocalDNS), off until Kubernetes 1.37: B and D would be without names. Turn it off in "
                 "terraform/cluster, or let the shop ask it (kustomize/components/security/netpol-shop.yaml)", stops=False)
    together = "" if len(set(servers.values())) > 1 else ", both on the same machine (a limitation that is known)"
    return f"{len(servers)} replicas, asked one by one{together}"


def requested(spec):
    """The CPU and the memory that the scheduler counts for a pod, in millicores and in MiB, as Kubernetes does it: its
    containers and its sidecars (containers of start that go on running) together; or, if it is more, one of its
    containers of start with the sidecars that started before it, since those of start run one after another, before the
    rest. Cilium asks for its CPU like that in AKS, in one container of start: a count of the containers alone said that
    it reserves nothing (first session). And what its class of runtime adds, if it has one."""
    of = lambda c, what, nothing: str(c.get("resources", {}).get("requests", {}).get(what, nothing))
    asks = lambda c: [1000 * e3.cpu(of(c, "cpu", "0")), mebibytes(of(c, "memory", "0"))]
    add = lambda a, b: [x + y for x, y in zip(a, b)]
    total, sidecars, start = [0.0, 0.0], [0.0, 0.0], [0.0, 0.0]
    for container in spec["containers"]:
        total = add(total, asks(container))
    for container in spec.get("initContainers", []):
        if container.get("restartPolicy") == "Always":
            sidecars = add(sidecars, asks(container))
            total, alone = add(total, asks(container)), sidecars
        else:
            alone = add(asks(container), sidecars)
        start = [max(x, y) for x, y in zip(start, alone)]
    total = [max(x, y) for x, y in zip(total, start)]
    return add(total, asks({"resources": {"requests": spec.get("overhead", {})}}))


def millicores(pods):
    """The CPU and the memory that some pods reserve, in millicores and in MiB."""
    total = [0.0, 0.0]
    for pod in pods:
        total = [x + y for x, y in zip(total, requested(pod["spec"]))]
    return [round(t) for t in total]


def mebibytes(quantity):
    number, unit = re.fullmatch(r"([\d.]+)([A-Za-z]*)", str(quantity)).groups()
    return float(number) * {"": 1 / 2**20, "k": 1000 / 2**20, "Ki": 1 / 1024, "Mi": 1, "M": 1e6 / 2**20, "Gi": 1024, "G": 1e9 / 2**20}[unit]


@asks("reserved", "What each machine gives out, and what is put in it that isn't ours, are what we counted on", 0.1, MEND, ["machines"])
def reserved(s):
    kept, pods, notes, more, seen = s.capacity["kept"], get("pods", "-A")["items"], [], 0, {}
    running = [p for p in pods if p["status"].get("phase") not in ("Succeeded", "Failed") and not OURS.fullmatch(p["metadata"]["namespace"])]
    for pool, nodes in sorted(s.machines().items()):
        expected = {who: [r["cpu"], r["memory"]] for part in ("everywhere", pool) for who, r in s.capacity.get(part, {}).items()}
        for node in nodes:
            cpus, gives = float(node["status"]["capacity"]["cpu"]), 1000 * e3.cpu(node["status"]["allocatable"]["cpu"])
            promised = 1000 * cpus - kept["cpu"][f"{cpus:g}"]
            if gives != promised:
                notes.append(f"{alias(node)} gives out {gives:g}m, and not {promised:g}m")
                more = max(more, promised - gives)
            there = collections.defaultdict(list)
            for p in running:
                if p["spec"].get("nodeName") == node["metadata"]["name"]:
                    there[owner(p)].append(p)
            found = {who: millicores(these) for who, these in there.items()}
            for who in sorted(found.keys() | expected.keys()):
                a, b = found.get(who, [0, 0]), expected.get(who, [0, 0])
                if a[0] != b[0]:
                    notes.append(f"{who} reserves {a[0]}m on {alias(node)}, and the list says {b[0]}m")
            extra = sum(f[0] for f in found.values()) - sum(e[0] for e in expected.values())
            more = max(more, extra)
            seen[alias(node)] = {"gives_out": {"cpu_m": gives, "memory_mib": round(mebibytes(node["status"]["allocatable"]["memory"]))},
                                 "max_pods": int(node["status"]["allocatable"]["pods"]),
                                 "reserved_m": {who: f[0] for who, f in sorted(found.items())}, "reserved_mib": sum(f[1] for f in found.values())}
    s.fact("reserved", seen)
    total = "; ".join(f"{name} gives out {m['gives_out']['cpu_m']:g}m and has {sum(m['reserved_m'].values())}m taken" for name, m in sorted(seen.items()))
    if notes:
        raise No(f"{listed(dict.fromkeys(notes), 6)}. {total}",
                 "Write it in ci/capacity.toml, and docker run ... ci capacity says whether everything still fits (ci/README.md). "
                 + (f"There are {more:g}m less than we counted on" if more > 0 else "There is as much room as we counted on, or more"),
                 MEND if more > 0 else NOTE)
    return total


@asks("images", "Every image gets to every machine that needs it, the shop's from the registry of GitHub", 0.2, MEND, ["cluster"])
def images(s):
    if s.pulling is None:
        s.pull()
    s.pulling["thread"].join()
    error = s.pulling.get("error")
    if isinstance(error, subprocess.CalledProcessError):
        raise NotLooked(f"kubectl: {error.stderr}")
    if error:
        refused = re.search(r"\b40[13]\b|unauthorized|denied|authorization", str(error), re.IGNORECASE)
        raise No(str(error), "Docker Hub gives so many downloads to each address, and this one has had them. It is over by itself in some hours: the rest of the "
                 "questions, if what is missing isn't of the shop, go on alone" if "toomanyrequests" in str(error) else "The registry of GitHub doesn't let the machines in "
                 "without a password: its packages have to be public, as they were born (ADR 0023). Look at them on GitHub" if refused else
                 "The image isn't where it is asked for: the component of the images names a digest that the CD didn't push (ci/component.py)")
    shop = {which: campaign.deployed(which, s.plan["components"]) for which in sorted({which for which, *_ in RUNS.values()})}
    used = sorted(set(re.findall(r"^\s*(?:- )?image: (\S+)\s*$", "\n".join(shop.values()), re.MULTILINE)))
    registry = [i for i in used if i.startswith("ghcr.io/")]
    s.fact("images", {"of_the_shop": used, "seconds": s.pulling["seconds"]})
    loose = [i for i in used if s.plan["components"] and "@sha256:" not in i]
    if loose:
        raise No(f"{listed(loose)}: not by digest", "ci/component.py writes the component of the images, in the pull request of the CD: is it in the revision that Argo CD reads?")
    return f"{len(used)} of the shop, {len(registry)} of them from the registry of GitHub, in {s.pulling['seconds']} s"


def syncs():
    """When Argo CD last wrote something of each application, and what. Not of the scenarios, which are asked for one by one."""
    ops = {a["metadata"]["name"]: a.get("status", {}).get("operationState") for a in get("applications.argoproj.io", "-n", "argocd")["items"]}
    return {name: (when(op.get("finishedAt") or op["startedAt"]), [r for r in (op.get("syncResult") or {}).get("resources", [])])
            for name, op in ops.items() if op and not name.startswith("boutique-")}


def waiting_for(s):
    """What Argo CD hasn't got ready."""
    late = campaign.behind(s.head)
    return scenario.missing_tools() + ([f"this checkout is at {s.head[:8]}, and {len(late)} applications aren't: {listed(late, 2)}"] if late else [])


@asks("argocd", "Argo CD has brought everything: synced, healthy, and at this commit", 5, MEND, ["dns"])
def argocd(s):
    if not scenario.get("application.argoproj.io", "scenarios", "-n", "argocd"):
        raise No("no session is open: the application that holds Istio, Kyverno and the scenarios isn't there",
                 "In AKS, terraform/argocd (terraform/README.md, step 5). In kind, argocd/session.sh start <this branch>")
    # The questions deploy D and A, which don't fit next to a production, and put one themselves when they need it.
    if following := scenario.production():
        raise No(f"{following} plays production, and follows git by itself", "argocd/session.sh production none: the questions put it themselves at the end")
    began = changed = time.time()
    seen = None
    while wrong := waiting_for(s):
        if wrong != seen:
            seen, changed = wrong, time.time()
        if time.time() - changed > STUCK or time.time() - began > APPS_TIMEOUT:
            raise No(listed(wrong), "kubectl describe application <its name> -n argocd says why. If it is something of ours, push what puts it right to the "
                     "branch of the session: Argo CD sees it within 3 min. If it only isn't at this commit, push it, or go to the one that it reads",
                     stops=bool(scenario.missing_tools()))
        time.sleep(5)
    apps = {a["metadata"]["name"]: a for a in get("applications.argoproj.io", "-n", "argocd")["items"]}
    added = apps["boutique-d"]["spec"]["source"].get("kustomize", {}).get("components", [])
    if added != s.plan["components"]:
        raise No(f"to each scenario Argo CD adds {added or 'nothing'}, and not {s.plan['components'] or 'nothing'}",
                 "It has been told that the cluster is another one: terraform/argocd gives it the parameter aks")
    s.fact("charts", {name: source["targetRevision"] for name, a in apps.items() for source in a["spec"].get("sources") or [a["spec"]["source"]]
                      if "chart" in source})
    return f"{len(apps)} applications at {s.head[:8]}, after {time.time() - began:.0f} s"


@asks("pending", "No pod is waiting for a place, for an image or for another try", 0.1, MEND, ["cluster"])
def pending(s):
    def wrong():
        out = []
        for p in get("pods", "-A")["items"]:
            name, status = f"{p['metadata']['namespace']}/{p['metadata']['name']}", p["status"]
            if status.get("phase") in ("Succeeded", "Failed") or p["metadata"]["namespace"].startswith("boutique-"):
                continue
            placed = next((c for c in status.get("conditions", []) if c["type"] == "PodScheduled"), {})
            if placed.get("status") == "False":
                out.append(f"{name} has no place: {placed.get('message', '')}")
            elif not ready(p) and "deletionTimestamp" not in p["metadata"]:
                out.append(f"{name} isn't ready: {e3.why_not(p)}")
        return out

    poll(time.time() + SETTLE, lambda: not wrong(), every=5)
    if found := wrong():
        raise No(listed(found), "«Insufficient cpu»: what it reserves doesn't fit, and reserved says who takes it. Otherwise, kubectl describe pod")
    pods = [p for p in get("pods", "-A")["items"] if p["status"].get("phase") == "Running"]
    s.fact("programs", {f"{p['metadata']['namespace']}/{owner(p)}": sorted({version(c["image"]) for c in p["spec"]["containers"]}) for p in pods
                        if not p["metadata"]["namespace"].startswith("boutique")})
    return f"{len(pods)} pods, all of them ready"


@asks("disk", "With every image in, each machine has disk left, and nothing will be thrown away", 0.1, MEND, ["images"])
def disk(s):
    found, wrong = {}, []
    for node in (n for nodes in s.machines().values() for n in nodes):
        path = f"/api/v1/nodes/{node['metadata']['name']}/proxy"
        has = json.loads(kubectl("get", "--raw", f"{path}/stats/summary"))["node"]["runtime"]["imageFs"]
        limits = json.loads(kubectl("get", "--raw", f"{path}/configz"))["kubeletconfig"]
        used = 100 - 100 * has["availableBytes"] / has["capacityBytes"]
        throws = limits["imageGCHighThresholdPercent"]
        found[alias(node)] = {"free_gb": round(has["availableBytes"] / 1e9, 1), "of_gb": round(has["capacityBytes"] / 1e9, 1),
                              "images_gb": round(has["usedBytes"] / 1e9, 1), "throws_away_at": throws}
        # Past its limit, the kubelet deletes the images that nobody is using: those of the next scenario, which would be
        # downloaded in the middle of a run.
        if used > throws - 10:
            wrong.append(f"{alias(node)} has {used:.0f} % of its disk taken, and from {throws} % on it deletes images")
    s.fact("disk", found)
    if wrong:
        raise No(listed(wrong), "The system of these machines is in their cache, of 50 GB, and can't grow: fewer images, or a size with more cache "
                 "(terraform/cluster/limits.tf)")
    return "; ".join(f"{name}, {d['free_gb']} GB free of {d['of_gb']}" for name, d in sorted(found.items()))


@asks("sources", "Prometheus reads each of its sources, in each machine", 0.5, MEND, ["argocd"])
def sources(s):
    nodes, replicas = len(get("nodes")["items"]), len(get("pods", "-n", "kyverno", "-l", "app.kubernetes.io/component=admission-controller")["items"])
    wanted = {"cilium-agent": nodes, "kubelet": nodes, "node-exporter": nodes, "kube-state-metrics": 1, "istiod": 1, "kyverno": replicas, "apiserver": 1}
    # And of each one, something that only it has and that a rule reads.
    has = {"cilium-agent": "cilium_forward_count_total", "kubelet": "container_cpu_usage_seconds_total", "kube-state-metrics": "kube_pod_created",
           "kubelet, the waits for a CPU": "container_pressure_cpu_waiting_seconds_total", "node-exporter": "node_cpu_seconds_total",
           "apiserver, the creation of a pod": 'apiserver_request_duration_seconds_sum{verb="POST", resource="pods"}',
           "apiserver, its admission": "apiserver_admission_webhook_admission_duration_seconds_sum"}

    def wrong():
        with campaign.prometheus() as url:
            with mttr.urllib.request.urlopen(f"{url}/api/v1/targets?state=active", timeout=30) as answer:
                targets = json.load(answer)["data"]["activeTargets"]
        out = []
        for name, n in wanted.items():
            these = [t for t in targets if re.search(rf"/(kube-prometheus-stack-)?(prometheus-)?{name}/\d+$", t["scrapePool"])]
            up = sum(t["health"] == "up" for t in these)
            errors = sorted({t["lastError"] for t in these if t["health"] != "up" and t["lastError"]})
            if up < n:
                out.append(f"{name}: {up} of {n}" + (f" ({listed(errors, 1)})" if errors else ", and it doesn't even look for the others"))
        # Of the last minute: Prometheus gives the last value that it has for 5 min, also of what it has just stopped keeping.
        return out + [f"{who}: nothing of it is kept" for who, metric in has.items() if not s.ask(f"count_over_time({metric}[1m])")]

    # Once Argo CD has written what it has to read, it takes a minute or more to get to it. And then, a minute of what it reads now.
    synced = {name: at for name, (at, _) in syncs().items()}
    time.sleep(max(0, max(synced[name] for name in ("kube-prometheus-stack", "observability")) + SETTLE - time.time()))
    with campaign.prometheus() as url, mttr.urllib.request.urlopen(f"{url}/api/v1/status/runtimeinfo", timeout=30) as answer:
        loaded = when(json.load(answer)["data"]["lastConfigTime"])
    time.sleep(max(0, loaded + 90 - time.time()))
    poll(time.time() + SETTLE, lambda: not wrong(), every=10)
    if found := wrong():
        raise No(listed(found, 6), "If it doesn't look for it, the name is another one: names says it. If nothing of it is kept, it has another name or isn't "
                 "in the lists of kind/prometheus-values.yaml. Without the API server, the time of the admission (H4b) comes from Kyverno")
    return f"{sum(wanted.values())} places, and {len(has)} metrics that the rules need"


@asks("shop", "Scenario D goes up whole: admitted, with its proxies, and with room in its machines", 1, MEND, ["argocd", "images"])
def shop(s):
    try:
        s.down()
        took = s.shop("d")
    except scenario.Problem as problem:
        pods = get("pods", "-n", "boutique-d")["items"]
        why = sorted({e3.why_not(p) for p in pods if not ready(p)} - {None})
        raise No(f"{problem}" + (f". Its pods say: {listed(why)}" if why else ""), "«Insufficient cpu»: lower what the shop reserves (Task 8). «exceeded quota» or «denied»: "
                 "kubectl get events -n boutique-d. An image that doesn't come: images") from None
    room = {}
    every = [p for p in get("pods", "-A")["items"] if p["status"].get("phase") not in ("Succeeded", "Failed")]
    for node in s.machines()["app"]:
        taken = millicores([p for p in every if p["spec"].get("nodeName") == node["metadata"]["name"]])[0]
        room[alias(node)] = round(1000 * e3.cpu(node["status"]["allocatable"]["cpu"])) - taken
    s.fact("room_with_d_m", room)
    pods = get("pods", "-n", "boutique-d")["items"]
    s.fact("seconds_to_deploy_d", took)
    return f"{len(pods)} pods, each with its proxy, in {took} s; left to reserve: {', '.join(f'{r}m in {m}' for m, r in sorted(room.items()))}"


@asks("e2e", "The whole shop works, page by page, with the policies of D on", 0.5, MEND, ["shop"])
def e2e(s):
    s.shop("d")
    kubectl("apply", "-k", str(ROOT / "e2e"), "-n", "boutique-d")
    try:
        job = lambda: {c["type"] for c in get("job", "e2e", "-n", "boutique-d")["status"].get("conditions", []) if c["status"] == "True"}
        poll(time.time() + E2E_TIMEOUT, lambda: job() & {"Complete", "Failed"}, every=2)
        ended = job()
        log = kubectl("logs", "job/e2e", "-n", "boutique-d", "-c", "k6", check=False)
    finally:
        kubectl("delete", "-k", str(ROOT / "e2e"), "-n", "boutique-d", "--ignore-not-found", "--timeout=60s", check=False)
    (s.out / "e2e.txt").write_text(log)
    passed = sum(int(n) for n in re.findall(r"checks_succeeded\D*[\d.]+% +(\d+) out of", log))
    failed = [line.strip() for line in log.splitlines() if "✗" in line]
    if "Complete" not in ended or not passed:
        last = (log.strip().splitlines() or ["they said nothing"])[-1]
        raise No(listed(failed) or f"the tests didn't get to their end in {E2E_TIMEOUT} s: {last}",
                 f"results/azure/{s.out.name}/e2e.txt has all they said. A page that fails with 503 and not in kind is a NetworkPolicy or a rule of the mesh that "
                 "stops who it shouldn't. If none works, the calls may be skipping the mesh, and D only takes those that come through it: cilium")
    return f"{passed} things looked at in its pages, all of them right"


def valid(run, do, means=MEND):
    """A run that isn't the one asked for proves nothing: why, as its own scripts say it."""
    if run["wrong"]:
        raise No(listed(run["wrong"]), f"{do}. Everything that it said is in {run['log']}", means)


def serving(run):
    """The shop worked before anything was done to it. Otherwise what failed while it was on proves nothing of it."""
    before = run["cost"].get("before") or {}
    worked = run["cost"].get("baseline", 1 - before["failed"] / before["pages"] if before else 1)
    if worked < 0.9:
        raise NotLooked(f"only {100 * worked:.0f} of every 100 pages worked before anything was done to the shop: e2e says which")


@asks("intruder", "The intruder doesn't read the carts, and it is a NetworkPolicy that stops it", 1.5, REDO, ["shop"])
def intruder(s):
    run = s.run("intruder")
    said = run["fault"].get("summary", {})
    got = {name: r for name, r in said.items() if name.startswith("intruder")}
    there = {p["metadata"]["name"] for p in get("networkpolicies", "-n", "boutique-d")["items"]}
    if run["wrong"] and "deny-all" not in there:
        raise No(f"{listed(run['wrong'], 1)}. And D has {len(there)} NetworkPolicies, without the one that closes everything",
                 "It isn't the cluster, it is what was deployed: kustomize/components/security")
    if any(r["in"] for r in got.values()):
        raise No(listed(f"{name} read the carts in {r['in']} of {r['attempts']} attempts" for name, r in got.items()),
                 "The NetworkPolicies of D don't stop it. If cilium says that it has them on, look at whether they are there: kubectl get netpol -n boutique-d", REDO)
    valid(run, "If nobody says that they stopped it, the counters of Cilium can't be read or have another name: names")
    by = sorted({who for r in got.values() for who in r["stopped_by"]})
    if by != ["NetworkPolicy"]:
        raise No(f"it is stopped by {', '.join(by) or 'nobody'}, and in kind it is the NetworkPolicy, which comes first",
                 "The security of the network isn't doing its part, and the one of the mesh covers for it: kubectl get netpol -n boutique-d", REDO)
    s.fact("intruder", said)
    control = said["impostor"]
    return f"0 of {sum(r['attempts'] for r in got.values())} attempts, and who is allowed got in {control['in']} of {control['attempts']} times"


@asks("probes", "With everything closed, the kubelet still gets to ask each pod whether it is well", 0.1, REDO, ["intruder"])
def probes(s):
    # It only means something if the policies are closing, which is what the intruder says. Also when this is asked alone.
    run = s.run("intruder")
    stopped = {who for name, r in run["fault"].get("summary", {}).items() if name.startswith("intruder") for who in r["stopped_by"]}
    if run["wrong"] or "NetworkPolicy" not in stopped:
        raise NotLooked("no policy has stopped anybody, so there may be nothing closed: intruder")
    pods = [p for p in get("pods", "-n", "boutique-d")["items"] if p["metadata"].get("ownerReferences")]
    asked = [p for p in pods if any("readinessProbe" in c for c in p["spec"]["containers"])]
    bad = [f"{p['metadata']['name']}: {'not ready' if not ready(p) else f'restarted {restarts(p)} times'}" for p in pods if not ready(p) or restarts(p)]
    if bad or not asked:
        raise No(listed(bad) or "no pod of the shop has a probe", "If they are stopped by the policies, B and D can't run here: this Cilium doesn't let in what comes "
                 "from the machine of the pod, and a rule has to", REDO)
    return f"{len(asked)} pods ready, without a restart, for {(time.time() - min(when(p['metadata']['creationTimestamp']) for p in pods)) / 60:.0f} min"


@asks("cut", "Chaos Mesh cuts the network of a single replica, and its probes still pass", 4.5, REDO, ["shop"])
def cut(s):
    run = s.run("gray")
    valid(run, "If it didn't reach its pods, its agent can't do its part in these machines (containerd, iptables, ip_set): "
          "kubectl logs -n chaos-mesh -l app.kubernetes.io/component=chaos-daemon. Without it there is no E2b, unless the fault is another one", REDO)
    return f"{', '.join(run['fault']['pods'])} without answering for {when(run['fault']['end']) - when(run['fault']['start']):.0f} s, and Kubernetes didn't notice"


@asks("breaker", "The circuit breaker takes out the replica that doesn't answer", 0.2, REDO, ["cut"])
def breaker(s):
    run = s.run("gray")
    valid(run, "Nobody knows without the fault: cut", REDO)
    serving(run)
    since, until = when(run["fault"]["start"]), when(run["fault"]["end"])
    query = f'max_over_time(namespace_service:outlier_ejections_active:max{{namespace="boutique-d", service="productcatalogservice"}}[{until - since:.0f}s])'
    time.sleep(max(0, until + campaign.LATE - time.time()))
    ejected = max((value for _, value in s.ask(query, until)), default=None)
    failed = run["cost"]["witness_during"]["share_failed"]
    s.fact("gray_failure", {"ejected": ejected, "purchases_failed_while_on": failed})
    said = f"{100 * failed:.0f} of every 100 purchases failed while it was on, and Prometheus saw {'nothing' if ejected is None else f'{ejected:.0f}'} taken out"
    if failed >= SAVED and not scenario.get("destinationrule.networking.istio.io", "productcatalogservice", "-n", "boutique-d"):
        raise No(said + ", and D has no circuit breaker", "It isn't the cluster, it is what was deployed: kustomize/components/resilience/circuit-breaker.yaml")
    if failed >= SAVED:
        raise No(said + ". In kind, 8 to 18, and one", "Ask mesh, and this one again. If it says the same, the mesh doesn't act on this Cilium: destroy it, and the plan B is the "
                 "Istio that AKS offers (AGENTS.md, Task 4)", REDO)
    if not ejected:
        raise No(said + ": the user was protected, and nobody can tell by whom", "The counters of the proxies don't get to Prometheus: sources, and observability/monitors.yaml")
    return said


@asks("mesh", "Every call goes through the mesh, which shares them out between the two replicas and encrypts them", 0.2, REDO, ["shop"])
def mesh(s):
    run = next((r for r in s.runs.values() if r["fault"].get("start") and r["described"]["rates"]), None) or s.run("gray")
    valid(run, "Nobody knows without its load", REDO)
    # The minute before the fault, when nothing was broken.
    at = when(run["fault"]["start"])
    received = 'namespace="boutique-d", reporter="destination"'
    of_catalog = f'increase(istio_requests_total{{{received}, destination_canonical_service="productcatalogservice"}}[1m])'
    replicas = {m["pod"]: v for m, v in s.ask(f"sum by (pod) ({of_catalog})", at) if v}
    secure = {m.get("connection_security_policy"): v
              for m, v in s.ask(f"sum by (connection_security_policy) (increase(istio_requests_total{{{received}}}[1m]))", at) if v}
    proxies = len(s.ask('up{job=~".*istio-proxies"} == 1', at))
    s.fact("mesh", {"calls_of_each_replica": sorted(round(v) for v in replicas.values()), "encrypted": secure.get("mutual_tls", 0) / (sum(secure.values()) or 1)})
    if not replicas:
        raise No(f"Prometheus has no call to the catalog, with {proxies} proxies read", "If no page works either (e2e), the calls don't go through the proxies, and with STRICT "
                 "nobody takes them: cilium says with which setting. Otherwise, it doesn't read the proxies (sources), or they don't see the calls: kind/README.md, «What the "
                 "proxy sees and does»", REDO)
    share = min(replicas.values()) / sum(replicas.values())
    if len(replicas) != 2 or share < 0.4:
        raise No(f"of the calls to the catalog, its replicas got {', '.join(f'{v:.0f}' for v in replicas.values())}", "The proxy isn't who chooses the replica: Cilium does, before it. "
                 "The circuit breaker can't act either. cilium says with which setting. Plan B (AGENTS.md, Task 4)", REDO)
    if set(secure) != {"mutual_tls"}:
        raise No(f"not all the calls are encrypted: {secure}", "With STRICT, none should get in otherwise: kubectl get peerauthentication -n boutique-d", REDO)
    return f"{proxies} proxies read; the two replicas of the catalog got {' and '.join(f'{v:.0f}' for v in sorted(replicas.values()))} calls in a minute, all encrypted"


@asks("kill", "Chaos Mesh kills a pod, and another one takes its place", 3, REDO, ["shop"])
def kill(s):
    run = s.run("kill")
    valid(run, "kubectl logs -n chaos-mesh -l app.kubernetes.io/component=controller-manager. Without it there is no E2", REDO)
    serving(run)
    new, cost = run["cost"]["new_pods"], run["cost"]
    if not new:
        raise No("no pod took the place of the one killed", "kubectl get events -n boutique-d", MEND)
    # The time of its admission (H4b, ADR 0022): what Kyverno and istiod took with it, in the minute after the kill.
    at = when(run["fault"]["start"])
    time.sleep(max(0, at + 90 - time.time()))
    took = {who: next((round(1000 * v, 1) for _, v in s.ask(f"max_over_time({rule}[90s])", at + 90)), None)
            for who, rule in (("kyverno", "kyverno:pod_admission_duration_seconds:mean_rate1m"), ("istiod", "istiod:sidecar_injection_duration_seconds:mean_rate1m"))}
    s.fact("kill", {"pod_ready_s": new[0]["ready_s"], "served_again_s": cost["served_again_s"], "purchases_failed": cost["witness_after"]["failed"],
                    "admission_ms": took})
    said = f"another one ready {new[0]['ready_s']} s later, and {cost['witness_after']['failed']} purchases failed"
    if missing := [who for who, ms in took.items() if ms is None]:
        raise No(f"{said}; but {' and '.join(missing)} said nothing of its admission", "Without it, H4b has no time of the admission in AKS: sources, "
                 "and the lists of observability/monitors.yaml", MEND, stops=False)
    return f"{said}; Kyverno took {took['kyverno']} ms with it, and istiod {took['istiod']} ms"


@asks("copies", "With the copies of Kyverno that there are, how often the new pod of a pod-kill waits seconds for the signature", 8, NOTE, ["shop"])
def copies(s):
    # Each copy of Kyverno remembers the images whose signature it has checked, for an hour; the new pod of a pod-kill may go to
    # one that never saw its image, and pay seconds of going to the registry and to Sigstore. In kind there is one copy, and
    # it never happens; in AKS three. It is measured as it is: it is what a cluster with the signature pays, and what H4b asks
    # (ADR 0029). Here, how often: COPIES kills of the catalog in D, each one alone in what Prometheus reads.
    s.shop("d")
    replicas = sorted(p["metadata"]["name"] for p in get("pods", "-n", "kyverno", "-l", "app.kubernetes.io/component=admission-controller")["items"])
    catalog = lambda: [p for p in get("pods", "-n", "boutique-d", "-l", "app=productcatalogservice")["items"] if "deletionTimestamp" not in p["metadata"]]
    kills = []
    for _ in range(COPIES):
        began = time.time()
        victim = catalog()[0]["metadata"]["name"]
        # As Chaos Mesh does it in E2: deleted at once, with no wait, and the ReplicaSet makes another.
        kubectl("delete", "pod", victim, "-n", "boutique-d", "--grace-period=0", "--force", "--wait=false")
        if not poll(time.time() + SETTLE, lambda: len([p for p in catalog() if ready(p)]) == 2 and victim not in [p["metadata"]["name"] for p in catalog()], every=1):
            raise No(f"no pod took the place of {victim} in {SETTLE} s", "kubectl get events -n boutique-d")
        kills.append(began)
        time.sleep(max(0, began + APART - time.time()))
    time.sleep(campaign.LATE)
    # The counters of each copy as they were read last before the kill, and 50 s after: what they went up is the new pod alone,
    # since the next kill comes 75 s after. Not increase(), which guesses what goes beyond the readings, nor a window that
    # begins with the kill: the first reading after it may already have the new pod in it, and then it went up nothing.
    of = 'resource_kind="Pod", resource_request_operation="create"'
    read = lambda what, at: {m["pod"]: v for m, v in s.ask(f"kyverno_admission_review_duration_seconds_{what}{{{of}}}", at)}
    each = []
    for began in kills:
        before, after = ({w: read(w, at) for w in ("sum", "count")} for at in (began - 1, began + 50))
        took = {c: after["sum"][c] - before["sum"].get(c, 0) for c in after["sum"] if after["sum"][c] > before["sum"].get(c, 0)}
        asked = sum(after["count"].values()) - sum(before["count"].values())
        each.append({"seconds": round(sum(took.values()), 3), "questions": round(asked), "copies": sorted(public(c) for c in took)})
    s.fact("copies", {"of_kyverno": len(replicas), "kills": each})
    if not any(k["questions"] for k in each):
        raise No(f"Kyverno said nothing of {COPIES} new pods", "its time isn't read: sources, and the list of observability/monitors.yaml", MEND)
    paid = [k["seconds"] for k in each if k["seconds"] >= PAID]
    said = (f"{len(paid)} of {COPIES} new pods waited more than {PAID:g} s for Kyverno, with {len(replicas)} copies: "
            + ", ".join(f"{1000 * k['seconds']:.0f} ms" for k in each))
    return said + (". It is a result of H4b: the runs that pay it are written down with it" if paid else "")


@asks("fits", "The noisy neighbor has a place next to scenario D", 4.5, MEND, ["shop"])
def fits(s):
    run = s.run("neighbor")
    if not run["fault"].get("node"):
        raise No(listed(run["wrong"]) or "it never ran", "With «Insufficient cpu», what D or the neighbor reserve has to be lowered (ADR 0009, Task 8): E3 can't be measured in D as it is")
    return f"{run['fault']['node']}, next to {len(run['fault'].get('shop_on_its_node', []))} pods of the shop"


@asks("limit", "The limit of D holds the neighbor, and the user doesn't notice it", 0.1, REDO, ["fits"])
def limit(s):
    run = s.run("neighbor")
    valid(run, "The neighbor wasn't the one asked for, so nothing can be said of the limit", REDO)
    serving(run)
    slower, used, most = run["cost"].get("times_slower_p95"), run["fault"]["used_cpu"], run["fault"]["limit_cpu"]
    s.fact("neighbor_in_d", {"times_slower": slower, "used_cpu": used, "limit_cpu": most})
    said = f"it used {used:.2f} CPU, with a limit of {most or 0:g}, and the slowest pages took {slower} times as long"
    if not most:
        raise No(said, "D gave it no limit: the LimitRange isn't there. kubectl get limitrange -n boutique-d", MEND)
    if not slower or slower >= NOTICED:
        raise No(said, "The limit is kept and the user notices all the same: something else is short in these machines. Ask again; if it goes on, H3 has to be looked at before the campaign "
                 "(docs/notas/isolation.md)", REDO)
    return said


@asks("control", "In A, without that limit, the same neighbor is noticed", 5.5, REDO, ["argocd", "images"])
def control(s):
    # Otherwise the answer of D would be worth nothing: a neighbor that bothers nobody needs no limit.
    run = s.run("neighbor-a")
    valid(run, "Without this one, limit only says that nobody noticed", MEND)
    serving(run)
    slower, used = run["cost"].get("times_slower_p95"), run["fault"]["used_cpu"]
    s.fact("neighbor_in_a", {"times_slower": slower, "used_cpu": used, "limit_cpu": run["fault"]["limit_cpu"]})
    said = f"it used {used:.2f} of the {run['fault']['node_cpu']:g} CPUs of its machine, and the slowest pages took {slower or 'more than'} times as long"
    if slower and slower < NOTICED:
        raise No(said, "It bothers nobody, so what limit says proves nothing: the neighbor has to be another one in these machines (ADR 0009)", REDO)
    return said if slower else f"it used {used:.2f} CPU, and more than 5 of every 100 pages failed"


# What has to have happened for a rule to have something: without it, empty is right.
NEED = {"node_direction:cilium_drops_policy_denied:increase1m": "intruder", "namespace_service:istio_requests_failed:increase1m": "gray"}


@asks("numbers", "Every number of the hypotheses is in Prometheus, and two who count the same say the same", 1, MEND, ["shop"])
def numbers(s):
    done = {name: r for name, r in s.record.get("runs", {}).items() if r["valid"]}
    if not any(name in done for name in ("gray", "kill", "neighbor")):
        raise NotLooked("there has been no valid run with a load to look at: cut, kill or fits")
    last = max(r["ended"] for r in done.values())
    time.sleep(max(0, last + campaign.LATE - time.time()))
    since = min(r["began"] for r in done.values())
    empty, found, unknown = [], 0, []
    # Where the API server is several, its rules are right to be empty: counters looks at them.
    several = bool(s.ask(SEVERAL_HEADS, last + campaign.LATE))
    for rule in export.records():
        if several and rule in OF_THE_HEAD:
            continue
        series = s.ask(f"count_over_time({rule}[{last + campaign.LATE - since:.0f}s])", last + campaign.LATE)
        # Those of a scenario, of one that was measured; the others say nothing of whose they are.
        series = [m for m, _ in series if m.get("namespace", "boutique-").startswith("boutique-")]
        if series:
            found += 1
        elif NEED.get(rule) in (None, *done):
            empty.append(rule)
        else:
            unknown.append(rule)
    # k6 counts the pages of the witness and sends them; its proxy counts them too, and Prometheus reads it.
    name, run = next((n, r) for n, r in done.items() if n in ("gray", "kill", "neighbor"))
    at, of = when(run["fault"]), f'namespace="boutique-{run["scenario"]}"'
    sent = sum(v for _, v in s.ask(f'namespace_role:k6_requests:rate1m{{{of}, role="witness"}}', at))
    seen = sum(v for _, v in s.ask(f"namespace:witness_requests:rate1m{{{of}}}", at))
    s.fact("numbers", {"rules_with_data": found, "empty": empty, "witness_pages_a_second": {"k6": round(sent, 2), "its_proxy": round(seen, 2)}})
    if empty:
        raise No(f"nothing in {listed(empty, 6)}", "Its source isn't read (sources), or what it reads isn't kept: the lists of kind/prometheus-values.yaml and of "
                 "observability/monitors.yaml. Put it right, push it, and ask for a fault and this one again: cut numbers")
    if not sent or not seen or abs(sent - seen) > 0.15 * max(sent, seen):
        raise No(f"of the witness, k6 counts {sent:.1f} pages a second, and its proxy {seen:.1f}", "One of the two isn't whole: sources, and the holes of Prometheus", MEND)
    if unknown:
        raise NotLooked(f"{found} rules have data, and nothing happened that {listed(unknown)} would count")
    return f"{found} rules, and {sent:.1f} pages a second of the witness for k6 and {seen:.1f} for its proxy"


# The rules that read the counters of the API server, and say nothing where it is several (observability/rules.yaml): where the
# one that answers has started at another time more than once in half an hour. Once is a restart.
OF_THE_HEAD = ("apiserver:pod_create_duration_seconds:mean_rate1m", "name:apiserver_admission_webhook_duration_seconds:mean_rate1m")
CHANGED = 'changes(process_start_time_seconds{job="apiserver"}[30m])'
SEVERAL_HEADS = f"{CHANGED} > 1"


@asks("counters", "The counters of the API server are of a single one, and don't jump", 0.3, MEND, ["argocd"])
def counters(s):
    # A managed control plane may be several, behind one address. Each has its own counters: read from one and then from another,
    # they go up and down, and Prometheus takes each time that they go down for a restart. A single one that was started again
    # is no harm: it goes down once, and that is what Prometheus expects. Where they are several, the time of the admission of
    # H4b comes from Kyverno and istiod, which are ours (ADR 0022; kill says whether it could be read), and the rules of the API
    # server have to say nothing: a mean across two copies would be a number that means nothing, in the results.
    # It asks what those rules ask, when the one that answers started: a counter only goes back if pods were created in between,
    # and two restarts of kind with none between them went back once (fault 59).
    born = {re.search(r"^process_start_time_seconds (\S+)", kubectl("get", "--raw", "/metrics"), re.MULTILINE)[1] for _ in range(8)}
    created = 'apiserver_request_duration_seconds_count{verb="POST", resource="pods", subresource=""}'
    if not (kept := s.ask(f"resets({created}[30m])")):
        raise NotLooked("Prometheus has no counter of the pods created: sources")
    if not (changed := s.ask(CHANGED)):
        raise NotLooked("Prometheus doesn't keep when the API server started: process_start_time_seconds, in the list of kind/prometheus-values.yaml")
    jumps, changes = max(v for _, v in kept), max(v for _, v in changed)
    restarted = any(time.time() - float(b) < 1800 for b in born)
    s.fact("api_servers", {"seen": len(born), "jumps_in_30_min": jumps, "changes_in_30_min": changes, "restarted": restarted})
    if len(born) > 1 or changes > 1:
        said = (f"{len(born)} API servers answered in 8 readings; in 30 min, the one that answered changed {changes:.0f} times, "
                f"and the counter of the pods created went back {jumps:.0f}")
        # While the one that answers keeps changing: before that, a single one gave numbers that were right.
        if mixed := [rule for rule in OF_THE_HEAD if s.ask(f"count_over_time(({rule} and on () {SEVERAL_HEADS})[30m:15s])")]:
            raise No(f"{said}, and {listed(mixed)} still give numbers, which mix them", "They have to say nothing where the API server that answers "
                     "changes: observability/rules.yaml, boutique.admission, and process_start_time_seconds in the list of kind/prometheus-values.yaml")
        raise No(f"{said}; its rules say nothing, as they should", "Nothing: the time of the admission (H4b) comes from Kyverno and istiod "
                 "(ADR 0022), and kill says whether it could be read. What the API server does inside (the quota, Pod Security) is measured in kind", NOTE)
    return f"{len(born)} answered in 8 readings, and in 30 min it changed {changes:.0f} times" + (", when it was started again" if restarted else "")


@asks("steady", "A quarter of an hour later, everything is still as git says, and nobody has had to put it right", 0.1, MEND, ["argocd"])
def steady(s):
    # AKS changes things by itself. If Argo CD puts one back, it syncs again, and again, and at any moment it may say Synced.
    rest = max(at for at, _ in syncs().values()) + QUIET - time.time()
    if rest > 0:
        say(f"waiting for the quarter of an hour since the last sync: {rest / 60:.0f} min")
        time.sleep(rest)
    now = syncs()
    again = {name: written for name, (at, written) in now.items() if time.time() - at < QUIET - 5}
    if again:
        what = sorted({f"{r['kind']} {r['name']}" for written in again.values() for r in written
                       if r.get("status") == "Synced" and r.get("message", "").endswith(("configured", "serverside-applied"))})
        ago = listed(f"{name}, {(time.time() - now[name][0]) / 60:.0f} min ago" for name in again)
        raise No(f"Argo CD had to sync again: {ago}" + (f". What it wrote: {listed(what)}" if what else ""),
                 "Somebody changes it and Argo CD puts it back. If it is AKS, the field goes in the ignoreDifferences of its application, or the object gets the annotation "
                 "that keeps AKS away (aks/istiod-values.yaml)")
    if wrong := waiting_for(s):
        raise No(listed(wrong), "kubectl describe application <its name> -n argocd says what is different")
    return f"{len(now)} applications, the last of them synced {(time.time() - max(at for at, _ in now.values())) / 60:.0f} min ago"


@asks("production", "A scenario plays production: Argo CD deploys it by itself, at the commit that it reads, and the campaign refuses to measure", 4, MEND, ["argocd"])
def production(s):
    took = s.produce(PRODUCTION)
    app = scenario.application(f"boutique-{PRODUCTION}")
    op, (sync, health, revision) = app["status"].get("operationState", {}), scenario.state(app)
    s.fact("production", {"scenario": PRODUCTION, "seconds": took})
    if not op.get("operation", {}).get("initiatedBy", {}).get("automated"):
        raise No(f"boutique-{PRODUCTION} was deployed by {op.get('operation', {}).get('initiatedBy')}, and not by Argo CD by itself",
                 "the ApplicationSet doesn't give it the automated sync: argocd/scenarios/templates/scenarios.yaml")
    if revision != s.head or (sync, health) != ("Synced", "Healthy"):
        raise No(f"boutique-{PRODUCTION} is {sync} and {health}, at {revision[:8]}", "kubectl describe application boutique-c -n argocd")
    if problems := scenario.untouched(f"boutique-{PRODUCTION}"):
        raise No(listed(problems), "what Argo CD doesn't look at: argocd/scenario.py check boutique-c")
    try:
        campaign.session_at(s.head)
        raise No("the campaign would measure with it", "campaign/campaign.py, session_at")
    except campaign.Stop as stop:
        refused = str(stop)
    return f"boutique-{PRODUCTION}, by itself, in {took} s, at {revision[:8]}; and the campaign says: {refused}"


def request(address, port, host, context=None, path="/"):
    """What a server answers to GET, by HTTP or HTTPS, asked as host: its first line, its headers, and the certificate."""
    with socket.create_connection((address, port), timeout=15) as plain:
        with (context.wrap_socket(plain, server_hostname=host) if context else plain) as conn:
            conn.sendall(f"GET {path} HTTP/1.1\r\nHost: {host}\r\nUser-Agent: azure/check.py\r\nConnection: close\r\n\r\n".encode())
            data = b""
            while b"\r\n\r\n" not in data and (chunk := conn.recv(65536)):
                data += chunk
            certificate = conn.getpeercert() if context else None
    head = data.split(b"\r\n\r\n")[0].decode(errors="replace").split("\r\n")
    return head[0], [tuple(h.split(": ", 1)) for h in head[1:] if ": " in h], certificate


def forwarded(port):
    """A port of the entrance, here, as kubectl port-forward gives it: in kind it has no address of outside."""
    child = subprocess.Popen(["kubectl", "port-forward", "-n", "entrance", "svc/shop-istio", f":{port}"], stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True)
    atexit.register(child.terminate)
    line = child.stdout.readline()
    if not (local := re.search(r"127\.0\.0\.1:(\d+)", line)):
        raise NotLooked(f"kubectl port-forward didn't start: {line.strip()}")
    return "127.0.0.1", int(local[1]), child


@asks("entrance", "From the internet, by its name, the production by HTTPS with a certificate that a browser believes, and HTTP sends there", 5, MEND, ["production"])
def entrance(s):
    s.produce(PRODUCTION)
    values = (ROOT / "entrance/values.yaml").read_text()
    began, wrong, last = time.time(), [], "it was never asked"
    if s.plan["provider"] == "kind":
        host = re.search(r"^\s+host: (\S+)", values, re.MULTILINE)[1]
        # The test authority that cert-manager made in the cluster: no browser believes it, and here it is believed by hand.
        if not poll(time.time() + SETTLE, lambda: (get("secret", "shop-tls", "-n", "entrance") or {}).get("data", {}).get("ca.crt"), every=2):
            raise No("cert-manager hasn't made the certificate of the entrance", "kubectl describe certificate -n entrance")
        authority = base64.b64decode(get("secret", "shop-tls", "-n", "entrance")["data"]["ca.crt"]).decode()
        address, https, _ = forwarded(443)
        _, plain, _ = forwarded(80)
        context, where = ssl.create_default_context(cadata=authority), "through a port-forward and with the test authority of the cluster: kind has no address of outside"
    else:
        label, region = (re.search(rf"^\s+{k}: (\S+)", values, re.MULTILINE)[1] for k in ("label", "region"))
        host, https, plain, context = f"{label}.{region}.cloudapp.azure.com", 443, 80, ssl.create_default_context()
        where = "from this computer, by its name, as anybody on the internet, with the authorities that it believes"

        def there():
            nonlocal last
            service = get("service", "shop-istio", "-n", "entrance") or {}
            ingress = (service.get("status", {}).get("loadBalancer", {}).get("ingress") or [{}])[0].get("ip")
            try:
                named = {a[4][0] for a in socket.getaddrinfo(host, 443, socket.AF_INET)}
            except OSError as error:
                last = f"the name isn't known yet: {error}"
                return None
            if ingress not in named:
                last = f"the name goes to {', '.join(sorted(named))}, and the entrance has {ingress or 'no address yet'}"
                return None
            try:
                request(ingress, https, host, context)
            except (OSError, ssl.SSLError) as error:
                last = f"by HTTPS: {error}"
                return None
            return ingress

        if not (address := poll(time.time() + ENTRANCE_TIMEOUT, there, every=10)):
            raise No(f"after {ENTRANCE_TIMEOUT // 60} min, {last}", "kubectl describe gateway,certificate,order,challenge -n entrance --context boutique-aks says where it "
                     "stopped. Let's Encrypt asks for its file through the entrance by plain HTTP: the balancer of Azure has to let it in, and it probes each port "
                     "by TCP (entrance/templates/gateway.yaml). If Let's Encrypt says that too many certificates were issued for azure.com, the free names of Azure "
                     "count as azure.com: its staging server (entrance/values.yaml, letsEncrypt), a push, and this question again, which will say that no browser "
                     "believes it, as it is")
    status, headers, certificate = request(address, https, host, context)
    said = lambda name: [v for k, v in headers if k.lower() == name]
    issuer = dict(x[0] for x in certificate["issuer"])
    if " 404 " in f"{status} ":
        wrong.append(f"by HTTPS it says {status}: the entrance goes to no scenario, and production is {scenario.production() or 'none'}")
    elif " 200 " not in f"{status} ":
        wrong.append(f"by HTTPS it says {status}")
    if not said("strict-transport-security"):
        wrong.append("without HSTS")
    if not any("Secure" in c for c in said("set-cookie")):
        wrong.append(f"its cookie isn't Secure: {said('set-cookie')}")
    redirect, sent, _ = request(address, plain, host)
    location = next((v for k, v in sent if k.lower() == "location"), "")
    if " 301 " not in f"{redirect} " or not location.startswith(f"https://{host}"):
        wrong.append(f"by plain HTTP it says {redirect} {location}, and not 301 to https://{host}")
    if s.plan["provider"] != "kind" and issuer.get("organizationName") != "Let's Encrypt":
        wrong.append(f"its certificate is signed by {issuer}, and not by Let's Encrypt")
    s.fact("entrance", {"host": host, "issuer": issuer, "seconds": round(time.time() - began), "hsts": said("strict-transport-security")})
    if wrong:
        raise No(listed(wrong), "frontend makes its cookie Secure and sends HSTS when the entrance says that the request came by HTTPS "
                 "(src/frontend/README.md, behind TLS); the redirection and the certificate are of entrance/templates")
    return (f"{host}, {where}: 200 with HSTS and the cookie Secure, signed by {issuer.get('organizationName') or issuer.get('commonName')}; "
            f"by plain HTTP, 301 to HTTPS; after {time.time() - began:.0f} s")


@asks("staging", "The staging of the CD goes up next to the production, passes the test of the shop, and leaves nothing", 6, MEND, ["production"])
def stage(s):
    # The same script that the job of GitHub runs, from here and with what kubectl has: the job only adds its way in, which
    # is tried when it runs in the session (.github/workflows/staging.yaml). At this commit, without a pull request.
    s.produce(PRODUCTION)
    began = time.time()
    env = {k: v for k, v in os.environ.items() if k not in ("GITHUB_ACTIONS", "GITHUB_TOKEN")}
    done = subprocess.run([sys.executable, str(HERE / "staging.py"), "--revision", s.head], capture_output=True, text=True, cwd=ROOT, env=env)
    (s.out / "staging.txt").write_text(done.stdout + done.stderr)
    lines = [line for line in done.stdout.splitlines() if re.match(r"^(yes|NO|NOT LOOKED AT), \w+: ", line)]
    s.fact("staging", {"seconds": round(time.time() - began), "steps": lines})
    if done.returncode:
        raise No(listed([line for line in lines if not line.startswith("yes")] or done.stderr.strip().splitlines()[-1:]),
                 f"results/azure/{s.out.name}/staging.txt has all that it said")
    if scenario.get("namespace", "boutique-staging"):
        raise No("the staging is still up", "azure/staging.py takes it down: kubectl delete application boutique-staging -n argocd")
    deployed = next((line.split(": ", 1)[1] for line in lines if line.startswith("yes, deploy: ")), "")
    return f"{deployed}; next to boutique-{PRODUCTION}, in {time.time() - began:.0f} s, and nothing of it is left"


# Asking

def show(name, answer):
    """An answer, to be read."""
    check = CHECKS[name]
    wrap = lambda text, first: textwrap.fill(public(str(text)), 130, initial_indent=first, subsequent_indent=" " * 16, break_long_words=False)
    said = answer["answer"].upper() if answer["answer"] != "yes" else "yes"
    print(f"{datetime.datetime.now():%H:%M:%S}  {said}, {name}: {check.question}", flush=True)
    print(wrap(answer["said"], "                "), flush=True)
    if answer["answer"] == "no":
        print(wrap(f"What to do: {answer['do']}.".replace("..", "."), "                "), flush=True)
        print(wrap(f"What it means: {answer['means']}", "                "), flush=True)


def answer(s, name):
    """One question, whatever happens in it."""
    began, check = time.time(), CHECKS[name]
    out = {"at": iso(began), "question": check.question}
    try:
        out |= {"answer": "yes", "said": check.ask(s)}
    except No as no:
        out |= {"answer": "no", "said": no.why, "do": no.do, "means": no.means, "stops": no.stops}
    except NotLooked as why:
        out |= {"answer": "not looked at", "said": str(why)}
    except (KeyboardInterrupt, SystemExit):
        raise
    except Exception as error:
        # The question broke: it is no answer, and the others go on.
        s.out.mkdir(parents=True, exist_ok=True)
        (s.out / f"{name}.error.txt").write_text(traceback.format_exc())
        out |= {"answer": "not looked at", "said": f"the question broke: {error}. All of it, in results/azure/{s.out.name}/{name}.error.txt"}
    return out | {"seconds": round(time.time() - began)}


def write(s, name, new):
    """The last answer of each question is the one that counts, and those before it stay behind."""
    old = s.record["answers"].get(name)
    if old:
        new["before"] = old.pop("before", []) + [old]
    s.record["answers"][name] = new
    s.save()


def ask_all(s, wanted):
    """The questions, in their order. Whoever needs one that said no isn't asked."""
    asked = {}
    for name in wanted:
        # Only of those asked now: alone, a question is asked because something has changed since they were.
        missing = [n for n in CHECKS[name].needs if n in asked and asked[n]["answer"] != "yes" and asked[n].get("stops", True)]
        if missing:
            new = {"at": iso(time.time()), "question": CHECKS[name].question, "answer": "not looked at", "seconds": 0,
                   "said": f"it has no sense without {', '.join(missing)}"}
        else:
            try:
                new = answer(s, name)
            except KeyboardInterrupt:
                for n in wanted[len(asked):]:
                    write(s, n, {"at": iso(time.time()), "question": CHECKS[n].question, "answer": "not looked at", "seconds": 0, "said": "it was cut"})
                raise
        asked[name] = new
        write(s, name, new)
        show(name, new)
        if name == "cluster" and new["answer"] != "yes":
            rest = wanted[1:]
            for n in rest:
                write(s, n, {"at": iso(time.time()), "question": CHECKS[n].question, "answer": "not looked at", "seconds": 0, "said": "it isn't the cluster"})
            say(f"nothing else is asked: {len(rest)} not looked at")
            return
        if name == "cluster" and "images" in wanted:
            s.pull()        # while the others are asked


def end(s, wanted):
    """What all of it says, and what to do now with a cluster that is on."""
    answers = {n: s.record["answers"][n] for n in CHECKS if n in s.record["answers"]}
    count = collections.Counter(answers[n]["answer"] for n in wanted if n in answers)
    print(f"\n{count['yes']} yes, {count['no']} no, {count['not looked at']} not looked at, of {len(wanted)}. All of it, in {s.file.relative_to(ROOT)}")
    redo, mend = ([n for n, a in answers.items() if a["answer"] == "no" and a["means"] == what] for what in (REDO, MEND))
    blind = [n for n, a in answers.items() if a["answer"] == "not looked at"]
    never = [n for n in CHECKS if n not in answers]
    if redo:
        print(f"SOMETHING HAS TO BE DONE AGAIN because of {', '.join(redo)}. Ask once more, only that. If it says the same, more time gives no more answers: destroy it.")
    if mend:
        print(f"To be put right: {', '.join(mend)}. One try each, now, if it is a push and a wait of 3 min. Otherwise, from home, with the cluster destroyed.")
    if blind:
        print(f"Nobody knows: {', '.join(blind)}. It isn't a yes: once what stops them is put right, they have to be asked.")
    if never:
        print(f"Not asked yet: {', '.join(never)}.")
    if not (redo or mend or blind or never):
        print("Everything has been answered. " + ("Destroy it now: terraform/README.md, and then python3 azure/left.py" if s.plan["euros_an_hour"] else ""))
    if s.plan["euros_an_hour"] and answers["cluster"]["answer"] == "yes":
        hours = (time.time() - min(when(n["metadata"]["creationTimestamp"]) for n in get("nodes")["items"])) / 3600
        print(f"The machines have been on for {hours:.1f} h: ~{hours * s.plan['euros_an_hour']:.2f} €, and it goes on.")
    return 0 if count["yes"] == len(wanted) else 1


def run(args):
    if unknown := set(args.checks) - CHECKS.keys():
        stop(f"there is no question {', '.join(sorted(unknown))}: python3 azure/check.py list")
    name = args.name or f"{args.what}-{datetime.date.today()}"
    only(tomllib.loads((HERE / f"{args.what}.toml").read_text())["context"])
    s = Session(args.what, name)
    s.out.mkdir(parents=True, exist_ok=True)
    lock = (s.out / ".lock").open("w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        stop(f"{name} is already being asked, by another process")
    # Alone or with the others, first of all whether it is the one.
    wanted = [n for n in CHECKS if n in args.checks or n == "cluster" or not args.checks]
    say(f"{len(wanted)} questions to the cluster {args.what} ({s.plan['context']}), ~{sum(CHECKS[n].minutes for n in wanted):.0f} min")
    code = 1
    try:
        ask_all(s, wanted)
        code = end(s, wanted)
    except KeyboardInterrupt:
        say("CUT: what hasn't been asked is not looked at")
        code = 130
    finally:
        if s.record["answers"].get("cluster", {}).get("answer") == "yes":
            left = s.clean()
            say(f"STILL THERE: {', '.join(left)}" if left else "nothing of this is left in the cluster")
    return code


def show_list():
    total = 0
    for check in CHECKS.values():
        print(f"{check.name:9} {check.question}")
        print(f"{'':9} {'less than a minute' if check.minutes < 1 else f'~{check.minutes:g} min'}; the worst that its «no» can mean: {check.means}"
              + (f"; it needs {', '.join(check.needs)}" if check.needs else ""))
        total += check.minutes
    print(f"\n{len(CHECKS)} questions, ~{total:.0f} min")


def compare(one, other):
    """What is different between two sessions: the answers, and what each thing was."""
    a, b = (json.loads(pathlib.Path(p).read_text()) for p in (one, other))

    def flat(value, path=""):
        if isinstance(value, dict):
            for k, v in value.items():
                yield from flat(v, f"{path}.{k}" if path else k)
        else:
            yield path, value

    for part in ("answers", "facts"):
        x, y = ({n: v["answer"] for n, v in r["answers"].items()} if part == "answers" else dict(flat(r["facts"])) for r in (a, b))
        different = [k for k in sorted(x.keys() | y.keys()) if x.get(k) != y.get(k)]
        print(f"{part}: {len(different)} different of {len(x.keys() | y.keys())}")
        for k in different:
            print(f"  {k}: {x.get(k, 'nothing')} | {y.get(k, 'nothing')}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("what", choices=["aks", "kind", "list", "compare"], help="the cluster that is asked, or list, or compare")
    parser.add_argument("checks", nargs="*", metavar="question", help="only these; all by default. For compare, the two files")
    parser.add_argument("--name", help="of the file of the answers (<cluster>-<date>)")
    args = parser.parse_args()
    if args.what == "list":
        return show_list()
    if args.what == "compare":
        return compare(*args.checks)
    # A pipeline that is cancelled sends SIGTERM: as Ctrl+C.
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    sys.exit(run(args))


if __name__ == "__main__":
    main()
