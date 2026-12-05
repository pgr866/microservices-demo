"""A cluster of AKS that isn't there: what azure/check.py would be told by it before anything of ours is in.

checks.py gives it to the questions that only read, as it was planned, and then with one thing different each time: each of
them has to be a «no». kind can't rehearse these, since it has no sizes, no zones and nothing of Azure's. What it proves is
that the questions see the difference, not that AKS is like this. It is made of:

- what Terraform plans (azure/aks.toml) and what we count on Azure to put in (ci/capacity.toml), with Cilium asking for
  its CPU as the first session saw it, in a container of start that runs before the others,
- and Cilium as Microsoft tries it for this version of Kubernetes, on 4 December 2026: the names, the ports and the settings
  of https://github.com/Azure/azure-container-networking, test/integration/manifests/cilium/v1.19/ebpf/overlay.
"""
import copy
import json
import re
import time

CILIUM_CONFIG = {"kube-proxy-replacement": "true", "bpf-lb-sock": "false", "bpf-lb-sock-hostns-only": "true", "cni-exclusive": "false",
                 "enable-k8s-networkpolicy": "true", "enable-policy": "default", "enable-l7-proxy": "true", "ipam": "delegated-plugin",
                 "routing-mode": "native", "prometheus-serve-addr": ":9962", "enable-endpoint-routes": "true"}
IDENTIFIER = "00000000-0000-0000-0000-000000000001"
# Who asks for what it reserves in a container of start, and not in its containers.
AT_START = {"cilium": "cilium-init-all"}


class Cluster:
    """Its objects, to be changed by who tries it."""

    def __init__(self, plan, capacity, version):
        self.version, self.config, self.counters = version, dict(CILIUM_CONFIG), "cilium_forward_count_total 1\n"
        self.nodes, self.pods, self.used = [], [], 0.4
        self.born, self.jumps = [1e9], 0            # each API server behind the address, and how often a counter went back
        self.mixed = False                          # whether the rules of the API server give numbers all the same
        self.listed = copy.deepcopy(capacity)       # what the list says that Azure puts in, which azure/check.py reads
        for pool, p in plan["pools"].items():
            for i in range(p["machines"]):
                self.node(pool, i, p, capacity)
        self.services = {"kubernetes": ({"component": "apiserver", "provider": "kubernetes"}, "https"), "kube-dns": ({"k8s-app": "kube-dns"}, "dns")}

    def node(self, pool, i, plan, capacity):
        name = f"aks-{pool}-12345678-vmss00000{i}"
        labels = {"pool": pool, "node.kubernetes.io/instance-type": plan["size"], "topology.kubernetes.io/zone": "spaincentral-1",
                  "kubernetes.azure.com/node-image-version": "AKSUbuntu-2404gen2containerd-202611.15.0"}
        key, _, rest = plan["taint"].partition("=")
        taints = [{"key": key, "value": rest.split(":")[0], "effect": rest.split(":")[1]}] if key else []
        info = {"osImage": "Ubuntu 24.04.3 LTS", "kernelVersion": "6.8.0-1030-azure", "containerRuntimeVersion": "containerd://2.1.4",
                "kubeletVersion": self.version}
        self.nodes.append({
            "metadata": {"name": name, "labels": labels},
            "spec": {"providerID": f"azure:///subscriptions/{IDENTIFIER}/resourceGroups/boutique-nodes/{name}", "taints": taints},
            "status": {"nodeInfo": info, "conditions": [{"type": "Ready", "status": "True"}],
                       "capacity": {"cpu": "2", "memory": "8128000Ki"},
                       "allocatable": {"cpu": f"{2000 - capacity['kept']['cpu']['2']}m", "memory": "6900000Ki", "pods": "50"}}})
        for who, r in capacity["everywhere"].items():
            self.pod(who, name, r, "DaemonSet")
        for who, r in capacity.get(pool, {}).items():
            self.pod(who, name, r, "ReplicaSet")

    def pod(self, who, node, asks, kind="DaemonSet", namespace="kube-system"):
        labels = {"k8s-app": {"coredns": "kube-dns"}.get(who, who)}
        requests = {"requests": {"cpu": f"{asks['cpu']}m", "memory": f"{asks['memory']}Mi"}}
        container = {"name": "cilium-agent" if who == "cilium" else who, "image": f"mcr.microsoft.com/{who}:v1.19.6",
                     "resources": {} if who in AT_START else requests}
        start = [{"name": AT_START[who], "image": container["image"], "resources": requests}] if who in AT_START else []
        if who == "cilium":
            container["ports"] = [{"containerPort": 9962, "hostPort": 9962, "name": "prometheus"}]
        self.pods.append({
            "metadata": {"name": f"{who}-{len(self.pods)}", "namespace": namespace, "labels": labels,
                         "ownerReferences": [{"kind": kind, "name": who + ("-5d8c6f7b9" if kind == "ReplicaSet" else "")}]},
            "spec": {"nodeName": node, "containers": [container], "initContainers": start},
            "status": {"phase": "Running", "podIP": "10.244.0.9", "conditions": [{"type": "Ready", "status": "True"}, {"type": "PodScheduled", "status": "True"}]}})
        return self.pods[-1]

    # What azure/check.py calls instead of kubectl.

    def get(self, kind, *words):
        words = list(words)
        option = lambda o: words[words.index(o) + 1] if o in words else None
        if kind == "nodes":
            return {"items": self.nodes}
        if kind == "configmap":
            return {"data": self.config}
        if kind == "service":
            labels, port = self.services[words[0]]
            return {"metadata": {"labels": labels}, "spec": {"clusterIP": "10.96.0.10", "ports": [{"name": port}]}}
        if kind == "pods":
            wanted = dict([option("-l").split("=")]) if option("-l") else {}
            return {"items": [p for p in self.pods if option("-n") in (None, p["metadata"]["namespace"])
                              and wanted.items() <= p["metadata"]["labels"].items()]}
        raise RuntimeError(f"the fake AKS doesn't know: get {kind} {' '.join(words)}")

    def ask(self, expression, at=None):
        if expression.startswith("resets("):
            return [({}, self.jumps)]
        # When the one that answers started changes at each reading where it is several, and once where one was started again.
        several = len(set(self.born)) > 1
        changes = 12 if several else int(time.time() - self.born[0] < 1800)
        # The rules of the API server: empty where it is several, unless they mix them.
        if "apiserver:" in expression or ":apiserver" in expression:
            return [({}, 4)] if self.mixed or not several else []
        if "process_start_time_seconds" in expression:
            return [] if expression.endswith("> 1") and changes <= 1 else [({}, changes)]
        raise RuntimeError(f"the fake AKS doesn't know the query: {expression}")

    def kubectl(self, *words, check=True):
        said = " ".join(words)
        if said.startswith("version"):
            return json.dumps({"serverVersion": {"gitVersion": self.version}})
        if re.search(r"pods/cilium-\d+:9962/proxy/metrics$", said):
            return self.counters
        if said == "get --raw /metrics":            # one of them answers, and the next time, another one
            self.born = self.born[1:] + self.born[:1]
            return f"process_start_time_seconds {self.born[0]}\n"
        if said.endswith("/stats/summary"):
            size = 48e9
            return json.dumps({"node": {"runtime": {"imageFs": {"availableBytes": size * (1 - self.used), "capacityBytes": size, "usedBytes": 9e9}}}})
        if said.endswith("/configz"):
            return json.dumps({"kubeletconfig": {"imageGCHighThresholdPercent": 85}})
        raise RuntimeError(f"the fake AKS doesn't know: {said}")
