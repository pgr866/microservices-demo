#!/usr/bin/env python3
"""Put the intruder or the noisy neighbor of E3 in a scenario, and write down what each one got.

    python3 isolation/e3.py boutique-b isolation/e3-intruder.yaml results/b-1
    python3 isolation/e3.py boutique-a isolation/e3-neighbor.yaml results/a-1 witness-a-1 300

The last two are the Job of k6 whose start counts, and the seconds from then to the neighbor. k6/run.sh calls it, and README.md
says what makes a run valid. It writes <dir>/fault.json; with a problem in it the run isn't valid, and the exit code is 1.
"""
import pathlib
import re
import secrets
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "chaos"))
from inject import get, iso, kubectl, run, wait, when  # noqa: E402

ROUNDS = 5      # attempts of each intruder
CART = "cart:e3"        # a cart as those of cartservice, which no user has


def create(namespace, path, container):
    """Creates the pods of a file, and waits until they run."""
    kubectl("create", "-n", namespace, "-f", path)

    def running():
        pods = get("pods", "-n", namespace, "-l", "app.kubernetes.io/part-of=e3")["items"]
        ready = [p for p in pods for c in p["status"].get("containerStatuses", []) if c["name"] == container and "running" in c["state"]]
        return pods if len(ready) == len(pods) else None

    return wait(120, running, "its pods didn't start")


def cpu(quantity):
    """200m or 2, in CPUs."""
    return int(quantity[:-1]) / 1000 if quantity.endswith("m") else float(quantity)


def neighbor(namespace, path, result):
    """From its start to its end: how much CPU it used, and next to whom."""
    pod, = create(namespace, path, "stress")
    name, node = pod["metadata"]["name"], pod["spec"]["nodeName"]
    limit = pod["spec"]["containers"][0]["resources"].get("limits", {}).get("cpu")

    # stress-ng says when it starts, when it ends and the time that it used: real, user and system.
    said = re.compile(r"^(\S+) [^\n]*dispatching hogs.* cpu +\d+ +([\d.]+) +([\d.]+) +([\d.]+).*\n(\S+) [^\n]*successful run completed",
                      flags=re.MULTILINE | re.DOTALL)
    log = lambda: said.search(kubectl("logs", "-n", namespace, name, "-c", "stress", "--timestamps"))
    start, real, user, system, end = wait(150, log, "the neighbor didn't end", every=1).groups()
    used = (float(user) + float(system)) / float(real)
    near = [p["metadata"] for p in get("pods", "-n", namespace)["items"] if p["spec"].get("nodeName") == node]
    result.update(start=iso(when(start)), end=iso(when(end)), node=node, limit_cpu=limit, used_cpu=round(used, 3),
                  victims=[m["name"] for m in near if m["labels"].get("app") == "frontend"],
                  shop_on_its_node=sorted(m["name"] for m in near if m["name"] != name))
    print(f"neighbor: from {result['start']} to {result['end']} on {node}, it used {used:.2f} CPU, with "
          + (f"a limit of {limit}" if limit else "no limit"), flush=True)

    # All of its limit; or, without one, what the others leave: at least a quarter of the node.
    enough = 0.9 * cpu(limit) if limit else cpu(get("node", node)["status"]["capacity"]["cpu"]) / 4
    if used < enough:
        raise RuntimeError(f"the neighbor used {used:.2f} CPU, less than the {enough:.2f} of the noise that was asked for (fault 50)")


def dropped(nodes):
    """The packets that the NetworkPolicies have dropped on some nodes, as Cilium counts them."""
    total = 0
    for agent in get("pods", "-n", "kube-system", "-l", "k8s-app=cilium")["items"]:
        if agent["spec"]["nodeName"] in nodes:
            metrics = kubectl("get", "--raw", f"/api/v1/namespaces/kube-system/pods/{agent['metadata']['name']}:9962/proxy/metrics")
            total += sum(float(line.rsplit(" ", 1)[1]) for line in metrics.splitlines()
                         if line.startswith("cilium_drop_count_total") and 'reason="Policy denied"' in line)
    return total


def intruder(namespace, path, result):
    """The three pods ask Redis for a cart, in turns: who got it, and whether it was the NetworkPolicy that stopped the others."""
    redis, = get("pods", "-n", namespace, "-l", "app=redis-cart")["items"]
    pods = {p["metadata"]["name"]: p["spec"]["nodeName"] for p in create(namespace, path, "tools")}
    nodes = {redis["spec"]["nodeName"], *pods.values()}
    secret = secrets.token_hex(8)
    kubectl("exec", "-n", namespace, redis["metadata"]["name"], "-c", "server", "--", "redis-cli", "HSET", CART, "secret", secret)

    def gets_in(pod):
        return secret in kubectl("exec", "-n", namespace, pod, "-c", "tools", "--", "timeout", "5", "redis-cli", "-h", "redis-cart",
                                 "HGET", CART, "secret", check=False)

    def control():
        if not gets_in("impostor"):
            raise RuntimeError("the control, which is allowed, didn't get in: the others prove nothing (fault 49)")

    def quiet():
        before = dropped(nodes)
        time.sleep(5)
        return dropped(nodes) == before

    wait(60, quiet, "packets are being dropped before anyone tries, and it didn't stop")
    result["start"] = iso(time.time())
    result["summary"] = {name: {"attempts": 0, "in": 0, "stopped_by": []} for name in pods if name != "impostor"}
    for _ in range(ROUNDS):
        for name, got in result["summary"].items():
            control()
            before = dropped(nodes)
            got["attempts"] += 1
            if gets_in(name):
                got["in"] += 1
            elif dropped(nodes) > before:
                got["stopped_by"] = ["NetworkPolicy"]
            else:
                raise RuntimeError(f"{name} didn't get in, and no NetworkPolicy says that it stopped it (fault 49)")
    control()
    result["end"] = iso(time.time())
    for name, got in result["summary"].items():
        print(f"{name}: read the carts in {got['in']} of {got['attempts']} attempts" + "".join(f"; stopped by the {s}" for s in got["stopped_by"]))


def e3(namespace, path, result):
    try:
        (neighbor if "neighbor" in path else intruder)(namespace, path, result)
    finally:
        kubectl("delete", "-n", namespace, "-f", path, "--ignore-not-found", "--timeout=60s")


if __name__ == "__main__":
    run(e3, *sys.argv[1:])
