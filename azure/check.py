#!/usr/bin/env python3
"""Ask a cluster everything that has to be true before the campaign is measured on it, and write down what it answers.

It is for the day when the cluster of AKS is on, at 0.40 € an hour, and it is rehearsed in kind: the same questions, one
after another, with what is different there in a file of each cluster (aks.toml, kind.toml). Almost nothing is done
here: who deploys, breaks and measures are the scripts of the experiment (argocd/, k6/, chaos/, isolation/, campaign/).
This one puts them in order and judges what they say.

    python3 azure/check.py list                       # the questions, in order, how long each takes and what a «no» means
    python3 azure/check.py aks                        # all of them, ~35 min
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
import collections
import datetime
import fcntl
import functools
import ipaddress
import json
import os
import pathlib
import re
import signal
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

# What a «no» means.
REDO = "SOMETHING HAS TO BE DONE AGAIN"
MEND = "it is put right from here"
NOTE = "it is only written down"

APPS_TIMEOUT = 900      # s for Argo CD to bring every tool: ~5 min in AKS, where each image is downloaded
QUIET = 900             # s that everything has to stay as git says
DNS_TIMEOUT = 180       # s for the pod that asks the DNS, its image included
E2E_TIMEOUT = 240       # s for the tests of the shop: ~30 in kind
SETTLE = 120            # s for a pod to be ready, or for Prometheus to have read once whoever has just started
MARGIN = 600            # s past its length after which a run is stuck
NOTICED = 1.5           # times slower the slowest pages have to be for the neighbor to have been noticed. In kind, 1.0 with its
                        # limit and from 3.9 to 8.5 without it (AGENTS.md, H3)
SAVED = 0.5             # the most purchases that may fail while a replica doesn't answer, with the circuit breaker. In kind, 8 to
                        # 16 of every 100 with it, and 81 to 88 without it (ADR 0007)
OURS = re.compile(r"argocd|boutique.*|chaos-mesh|default|istio-system|k6|kyverno|monitoring")       # namespaces; the others, of who runs the cluster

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
    """It was looked at, and it isn't so: what happens, what to do, and what it means."""

    def __init__(self, why, do, means=MEND):
        super().__init__(why)
        self.why, self.do, self.means = why, do, means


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


# What is public

def public(value):
    """The same without what says whose account it is. The errors of kubectl and of Azure are full of it."""
    if isinstance(value, dict):
        return {public(k): public(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [public(v) for v in value]
    if not isinstance(value, str):
        return value

    def address(match):
        try:
            return match[0] if ipaddress.ip_address(match[0]).is_private else "<address>"
        except ValueError:
            return match[0]

    for what, instead in ((r"\b[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}\b", "<identifier>"),
                          (r"\b[\w.-]+\.azurecr\.io\b", "<registry>"), (r"\b[\w.-]+\.azmk8s\.io\b", "<API server>"),
                          (r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b", "<email>"), (r"\baks-(\w+)-\d+-vmss0*(\w)", r"\1-\2"),
                          (r"(?<![\d.])\d{1,3}(?:\.\d{1,3}){3}(?![\d.])", address)):
        value = re.sub(what, instead, value)
    return value


# The session

def only(context):
    """kubectl, here and in everything that is started from here, with this cluster and no other."""
    done = subprocess.run(["kubectl", "config", "view", "--raw", "--flatten", "--minify", "--context", context],
                          capture_output=True, text=True)
    if done.returncode:
        sys.exit(f"kubectl doesn't know the context {context}: {done.stderr.strip()} (for AKS, terraform/README.md, step 4)")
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
        self.scenario, self.runs, self.pulling = None, {}, None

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
        if self.scenario == which:
            return None
        if self.scenario is None:
            campaign.clean()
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
        self.runs[name] = run
        return run

    def ask(self, expression, at=None):
        """A query of Prometheus: each series with its labels, and its value."""
        with campaign.prometheus() as url:
            return [(r["metric"], float(r["value"][1])) for r in mttr.prometheus(url, expression, at or time.time())]

    def clean(self):
        """Nothing of this stays in the cluster, however it ends."""
        kubectl("delete", "daemonset", "images-app", "images-carga", "-n", "default", "--ignore-not-found", check=False)
        kubectl("delete", "pod", "check-dns", "-n", "default", "--ignore-not-found", "--grace-period=0", "--force", check=False)
        if self.scenario:
            campaign.clean()
            self.scenario = None
        left = [f"{o['kind']} {o['metadata']['name']}" for o in get("daemonsets,pods", "-n", "default", "-l", "azure-check")["items"]]
        return left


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
    things = list(things)
    return "; ".join(things[:most]) + (f"; and {len(things) - most} more" if len(things) > most else "")


@asks("cluster", "It is the cluster that was asked for, and it lets us in", 0.1, MEND)
def cluster(s):
    nodes = get("nodes")["items"]
    of = {n["spec"].get("providerID", "nobody").split(":")[0] for n in nodes}
    if of != {s.plan["provider"]}:
        raise No(f"the machines behind {s.plan['context']} are of {', '.join(sorted(of)) or 'nobody'}, and not of {s.plan['provider']}",
                 "The context points to another cluster. Nothing has been asked to it. Get the credentials again (terraform/README.md, step 4)")
    if kubectl("auth", "can-i", "*", "*", "--all-namespaces", check=False).strip() != "yes":
        raise No("the cluster lets us in, and not do everything in it", "A permission that has just been given takes up to 10 min. Otherwise, "
                 "terraform/bootstrap.sh gives it")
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
                 "its pod. Ask again")
    if told != [service]:
        raise No(f"the pods ask {', '.join(told)}, and not {service}, the DNS that the NetworkPolicies let them ask",
                 "Azure has put a DNS in each machine (LocalDNS), off until Kubernetes 1.37: B and D would be without names. Turn it off in "
                 "terraform/cluster, or let the shop ask it (kustomize/components/security/netpol-shop.yaml)")
    together = "" if len(set(servers.values())) > 1 else ", both on the same machine (a limitation that is known)"
    return f"{len(servers)} replicas, asked one by one{together}"


def millicores(pods):
    """The CPU and the memory that some pods reserve, in millicores and in MiB."""
    total = [0.0, 0.0]
    for container in (c for p in pods for c in p["spec"]["containers"] + [i for i in p["spec"].get("initContainers", []) if i.get("restartPolicy") == "Always"]):
        asked = container.get("resources", {}).get("requests", {})
        total[0] += 1000 * (e3.cpu(asked.get("cpu")) or 0)
        total[1] += mebibytes(asked.get("memory", "0"))
    return [round(t) for t in total]


def mebibytes(quantity):
    number, unit = re.fullmatch(r"([\d.]+)([A-Za-z]*)", str(quantity)).groups()
    return float(number) * {"": 1 / 2**20, "k": 1000 / 2**20, "Ki": 1 / 1024, "Mi": 1, "M": 1e6 / 2**20, "Gi": 1024}[unit]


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


@asks("images", "Every image gets to every machine that needs it; in AKS, the shop's from the registry", 0.2, MEND, ["cluster"])
def images(s):
    if s.pulling is None:
        s.pull()
    s.pulling["thread"].join()
    error = s.pulling.get("error")
    if isinstance(error, subprocess.CalledProcessError):
        raise NotLooked(f"kubectl: {error.stderr}")
    if error:
        refused = re.search(r"401|403|unauthorized|denied", str(error), re.IGNORECASE)
        raise No(str(error), "The registry doesn't let the machines in: the permission that terraform/cluster gives them (AcrPull) takes up to 10 min. "
                 "Ask again; if it goes on, it isn't there" if refused else
                 "The image isn't where it is asked for: terraform/push-images.sh, and its commit in the branch of the session")
    shop = {which: campaign.deployed(which, s.plan["components"]) for which in sorted({which for which, *_ in RUNS.values()})}
    used = sorted(set(re.findall(r"^\s*(?:- )?image: (\S+)\s*$", "\n".join(shop.values()), re.MULTILINE)))
    registry = [i for i in used if ".azurecr.io/" in i]
    s.fact("images", {"of_the_shop": used, "seconds": s.pulling["seconds"]})
    loose = [i for i in used if s.plan["components"] and "@sha256:" not in i]
    if loose:
        raise No(f"{listed(loose)}: not by digest", "terraform/push-images.sh writes the component of the images: is it in the branch of the session?")
    return f"{len(used)} of the shop, {len(registry)} of them from the registry of Azure, in {s.pulling['seconds']} s"


def waiting_for(s):
    """What Argo CD hasn't got ready."""
    return scenario.missing_tools() + [f"{late}: this checkout is at {s.head[:8]}" for late in campaign.behind(s.head)]


@asks("argocd", "Argo CD has brought everything: synced, healthy, and at this commit", 5, MEND, ["dns"])
def argocd(s):
    if get("applications.argoproj.io", "-n", "argocd", "-l", "app.kubernetes.io/part-of=scenarios")["items"] == [] and s.cluster == "kind":
        raise No("no session is open", "argocd/session.sh start <this branch>")
    began, wrong = time.time(), []
    while wrong := waiting_for(s):
        if time.time() - began > APPS_TIMEOUT:
            raise No(listed(wrong), "kubectl describe application <its name> -n argocd says why. If it is something of ours, push what puts it right to the "
                     "branch of the session: Argo CD sees it within 3 min")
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
        return out + [f"{who}: nothing of it is kept" for who, metric in has.items() if not s.ask(metric)]

    poll(time.time() + SETTLE, lambda: not wrong(), every=10)
    if found := wrong():
        raise No(listed(found, 6), "If it doesn't look for it, the name is another one: names says it. If nothing of it is kept, it has another name or isn't "
                 "in the lists of kind/prometheus-values.yaml. Without the API server, the time of the admission (H4b) comes from Kyverno")
    return f"{sum(wanted.values())} places, and {len(has)} metrics that the rules need"


@asks("counters", "The counters of the API server are of a single one, and don't jump", 0.3, MEND, ["sources"])
def counters(s):
    # A managed control plane may be several, behind one address. Each has its own counters: read from one and then from another,
    # they go up and down, and Prometheus takes each time that they go down for a restart.
    born = {re.search(r"^process_start_time_seconds (\S+)", kubectl("get", "--raw", "/metrics"), re.MULTILINE)[1] for _ in range(8)}
    created = 'apiserver_request_duration_seconds_count{verb="POST", resource="pods", subresource=""}'
    jumps = sum(v for _, v in s.ask(f"resets({created}[30m])"))
    s.fact("api_servers", {"seen": len(born), "jumps_in_30_min": jumps})
    if jumps:
        raise No(f"{len(born)} API servers answered, and in 30 min the counter of the pods created went back {jumps:.0f} times",
                 "The time of the admission (H4b) can't come from here: it comes from Kyverno and from istiod, which are ours (kyverno_admission_review_duration_seconds). "
                 "observability/rules.yaml, boutique.admission")
    return f"{len(born)} answered in 8 readings, and no counter went back in 30 min"


@asks("steady", "A quarter of an hour later, everything is still as git says, and nobody has had to put it right", 3, MEND, ["argocd"])
def steady(s):
    # AKS changes things by itself. If Argo CD puts one back, it syncs again, and again, and at any moment it may say Synced.
    def last():
        apps = [a for a in get("applications.argoproj.io", "-n", "argocd")["items"] if not a["metadata"]["name"].startswith("boutique-")]
        ops = {a["metadata"]["name"]: a.get("status", {}).get("operationState", {}) for a in apps}
        return {name: when(op.get("finishedAt") or op["startedAt"]) for name, op in ops.items() if op}, ops

    began = time.time()
    first, _ = last()
    rest = max(first.values()) + QUIET - began
    if rest > 0:
        say(f"waiting for the quarter of an hour since the last sync: {rest / 60:.0f} min")
        time.sleep(rest)
    now, ops = last()
    again = [f"{name}, {(time.time() - t) / 60:.0f} min ago" for name, t in now.items() if time.time() - t < QUIET - 5]
    if again:
        what = sorted({f"{r['kind']} {r['name']}" for a in again for r in (ops[a.split(",")[0]].get("syncResult") or {}).get("resources", [])
                       if r.get("status") == "Synced" and r.get("message", "").endswith(("configured", "serverside-applied"))})
        raise No(f"Argo CD had to sync again: {listed(again)}" + (f". What it wrote: {listed(what)}" if what else ""),
                 "Somebody changes it and Argo CD puts it back. If it is AKS, the field goes in the ignoreDifferences of its application, or the object gets the annotation "
                 "that keeps AKS away (aks/istiod-values.yaml)")
    if wrong := waiting_for(s):
        raise No(listed(wrong), "kubectl describe application <its name> -n argocd says what is different")
    return f"{len(now)} applications, the last of them synced {(time.time() - max(now.values())) / 60:.0f} min ago"


# Asking

def show(name, answer):
    """An answer, to be read."""
    check = CHECKS[name]
    wrap = lambda text, first: textwrap.fill(public(str(text)), 130, initial_indent=first, subsequent_indent=" " * 16, break_long_words=False)
    print(f"{datetime.datetime.now():%H:%M:%S}  {answer['answer'].upper() if answer['answer'] != 'yes' else 'yes'}: {check.question}", flush=True)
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
        out |= {"answer": "no", "said": no.why, "do": no.do, "means": no.means}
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
    if "images" in wanted:
        s.pull()
    for name in CHECKS:
        if name not in wanted:
            continue
        # Only of those asked now: alone, a question is asked because something has changed since they were.
        missing = [n for n in CHECKS[name].needs if n in wanted and s.record["answers"].get(n, {}).get("answer") != "yes" and senseless(s, n)]
        if missing:
            new = {"at": iso(time.time()), "question": CHECKS[name].question, "answer": "not looked at", "seconds": 0,
                   "said": f"without {', '.join(missing)} it has no sense"}
        else:
            new = answer(s, name)
        write(s, name, new)
        show(name, new)


def senseless(s, name):
    """Whether what depends on a question that didn't say yes has lost its sense. Not with one that is only written down."""
    return s.record["answers"].get(name, {}).get("means") != NOTE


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
    if s.plan["euros_an_hour"]:
        hours = (time.time() - min(when(n["metadata"]["creationTimestamp"]) for n in get("nodes")["items"])) / 3600
        print(f"The machines have been on for {hours:.1f} h: ~{hours * s.plan['euros_an_hour']:.2f} €, and it goes on.")
    return 0 if count["yes"] == len(wanted) else 1


def run(args):
    if unknown := set(args.checks) - CHECKS.keys():
        sys.exit(f"there is no question {', '.join(sorted(unknown))}: python3 azure/check.py list")
    name = args.name or f"{args.what}-{datetime.date.today()}"
    only(tomllib.loads((HERE / f"{args.what}.toml").read_text())["context"])
    s = Session(args.what, name)
    s.out.mkdir(parents=True, exist_ok=True)
    lock = (s.out / ".lock").open("w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        sys.exit(f"{name} is already being asked, by another process")
    # Alone or with the others, first of all whether it is the one.
    wanted = [n for n in CHECKS if n in args.checks or n == "cluster" or not args.checks]
    say(f"{len(wanted)} questions to the cluster {args.what} ({s.plan['context']}), ~{sum(CHECKS[n].minutes for n in wanted):.0f} min")
    code = 1
    try:
        ask_all(s, wanted)
        code = end(s, wanted)
    except KeyboardInterrupt:
        for n in wanted:
            if s.record["answers"].get(n, {}).get("at", "") < s.record["begun"] or n not in s.record["answers"]:
                write(s, n, {"at": iso(time.time()), "question": CHECKS[n].question, "answer": "not looked at", "seconds": 0, "said": "it was cut"})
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
