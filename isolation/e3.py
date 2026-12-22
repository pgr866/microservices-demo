#!/usr/bin/env python3
"""Put the intruder or the noisy neighbor of E3 in a scenario, and say whether the run is valid.

They are pods (e3-intruder.yaml, e3-neighbor.yaml), not experiments of Chaos Mesh; k6/run.sh calls this
script as it calls chaos/inject.py, with the same two commands (README.md):

check   before anything is spent: nothing of E3 left from another run, no experiment of Chaos Mesh that may
        act, the pods admitted in the namespace as their file has them, and their victim ready.
run     waits for k6 to start and for its moment, if the run has a load; creates the pods, follows them, and
        deletes them whatever happens, also on Ctrl+C.

THE INTRUDER. A "no" only counts if something says no: the intruder that can't reach redis-cart because Redis
is down gets, word for word, the answer of the one that a NetworkPolicy stops (fault 49 of
docs/fault-catalog.md). So:

- It is asked for a secret that this script has just put in Redis, as one more cart. Getting it is the only
  yes: a port that answers isn't, since it is the pod's own proxy that answers.
- Before and after each attempt, the control, the same image and command on the same node with the identity
  that is allowed, has to get it.
- Each "no" has to have a layer that says it: packets that a NetworkPolicy dropped on the nodes of the two
  ends, or connections that the proxy of redis-cart refused by identity.

THE NEIGHBOR. One that bothers no one looks like a scenario that protects everyone, whatever the reason (faults
50 and 51). So it has to be the one of its file:

- With the CPU that its file reserves, in every scenario, and not what the namespace fills in; the limit is
  what the scenario gives it.
- On the node of a pod of frontend, which is the same at the end and hasn't been restarted.
- With a thread for each CPU of its node, always busy, so that none is ever free for the others, and for as long
  as its file says.
- Using what that gives it: with a limit, all that it lets it (within 10 %); without one, whatever the others leave,
  and at least a quarter of the node. How much is left depends on them, and in AKS the shop needs a good part of
  the 2 CPUs of each node.

stress-ng says in its log when it started and ended, to the millisecond, how many threads it ran and how much CPU
they used.

What it cost the user isn't said here, but in k6/slowdown.py: a valid neighbor that bothers no one is a result.

It writes <dir>/fault.json: what was done and when, and the problems: with any, the run is not valid, and the
exit code is 1. Of the intruder, each attempt, with its answer, how long it took and who stopped it; of the
neighbor, its node, the pods there, its limit and the CPU it used.

    python3 isolation/e3.py check <namespace> isolation/e3-intruder.yaml
    python3 isolation/e3.py run <namespace> isolation/e3-neighbor.yaml <dir> [--job witness-a-1 --after 180]

Only the standard library of Python, and kubectl on the cluster.
"""
import argparse
import json
import pathlib
import re
import secrets
import signal
import sys
import time

# What every fault of a run needs (kubectl, times, the start of k6) is already there.
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "chaos"))
from inject import experiments, get, iso, kubectl, poll, ready, restarts, seconds, start_of, when  # noqa: E402

PART = "app.kubernetes.io/part-of=e3"
START_TIMEOUT = 120     # s for the pods to run, the image and the proxy included: 2 to 5 with the image there
END_TIMEOUT = 30        # s past its length for the neighbor to end
ROUNDS = 5              # attempts of each intruder
ANSWER_TIMEOUT = 5      # s that each attempt waits for an answer
SETTLE = 5              # s without a packet dropped before the first attempt: new proxies lose a few
CART = "cart:e3"        # a cart as those of cartservice, which no user has
VICTIM = "frontend"     # whom the neighbor is put next to (its affinity)


def load(namespace, path, dry_run):
    """The pods of a file: as they are in it (client), or as the API server would create them (server)."""
    text, pods = kubectl("create", "-n", namespace, "-f", path, f"--dry-run={dry_run}", "-o", "json"), []
    while text := text.lstrip():
        pod, end = json.JSONDecoder().raw_decode(text)
        pods.append(pod)
        text = text[end:]
    return pods


def is_neighbor(path):
    return "neighbor" in pathlib.Path(path).name


def left():
    return [f"{p['metadata']['namespace']}/{p['metadata']['name']}" for p in get("pods", "-A", "-l", PART)["items"]]


def containers(pod):
    """The state of each container of a pod, by name; the proxy is an init container that keeps running."""
    status = pod["status"]
    return {c["name"]: c for c in status.get("initContainerStatuses", []) + status.get("containerStatuses", [])}


def running(pod, container):
    return "running" in containers(pod).get(container, {}).get("state", {})


def why_not(pod):
    """Why a pod isn't running, as far as Kubernetes says."""
    said = [c.get("message") for c in pod["status"].get("conditions", []) if c["status"] == "False"]
    said += [c["state"]["waiting"].get("message") or c["state"]["waiting"].get("reason")
             for c in containers(pod).values() if "waiting" in c.get("state", {})]
    return "; ".join(dict.fromkeys(m for m in said if m)) or pod["status"].get("phase")


def check(namespace, path):
    """Everything that can be known before the load starts; the list of what is wrong."""
    problems = []
    if pods := left():
        problems.append(f"still there from another run: {', '.join(pods)}")
    if chaos := experiments():
        problems.append(f"an experiment of Chaos Mesh is still there, it may act at any moment: {', '.join(chaos)}")
    victim = VICTIM if is_neighbor(path) else "redis-cart"
    pods = get("pods", "-n", namespace, "-l", f"app={victim}")["items"]
    if not pods or not all(map(ready, pods)):
        problems.append(f"{victim} has {len(pods)} pods, {sum(map(ready, pods))} ready")
    try:
        admitted = load(namespace, path, "server")
    except RuntimeError as error:
        # What would be measured then is the admission: not the network, which the intruder never tried, nor
        # the limits, which the neighbor never met.
        problems.append(f"{namespace} doesn't admit it: {error}")
        return problems
    if is_neighbor(path):
        print(f"neighbor: in {namespace} {resources(load(namespace, path, 'client')[0], admitted[0], problems)[1]}", flush=True)
    return problems


def create(namespace, path, container, problems):
    """Create the pods of a file and wait until they run, by name; with a problem for each one that doesn't."""
    kubectl("create", "-n", namespace, "-f", path)

    def pods():
        return get("pods", "-n", namespace, "-l", PART)["items"]

    poll(time.time() + START_TIMEOUT, lambda: all(running(p, container) for p in pods()))
    created = {p["metadata"]["name"]: p for p in pods()}
    problems += [f"{name} isn't running after {START_TIMEOUT} s: {why_not(p)}"
                 for name, p in created.items() if not running(p, container)]
    return created


def cpu(quantity):
    """A quantity of CPU of Kubernetes, as 200m or 2, in CPUs; None if there is none."""
    if quantity is None:
        return None
    return int(quantity[:-1]) / 1000 if quantity.endswith("m") else float(quantity)


def resources(wanted, pod, problems):
    """The CPU that the neighbor reserves and the limit it got, against its file; and the same, to be read."""
    asked = cpu(wanted["spec"]["containers"][0].get("resources", {}).get("requests", {}).get("cpu"))
    got = pod["spec"]["containers"][0].get("resources", {})
    reserved, limit = (cpu(got.get(k, {}).get("cpu")) for k in ("requests", "limits"))
    if not asked:
        problems.append("the neighbor reserves no CPU in its file: the LimitRange of B and D gives it some, and A and C none, so "
                        "they would be two different neighbors")
    elif reserved != asked:
        problems.append(f"the neighbor reserves {reserved} CPU, and not the {asked} of its file")
    return ({"reserved_cpu": reserved, "limit_cpu": limit},
            f"reserves {reserved or 0:g} CPU, with " + (f"a limit of {limit:g}" if limit else "no limit"))


def neighbor(namespace, path, result):
    """The noisy neighbor, from its first moment to its last: where it was and what it used."""
    problems = result["problems"]
    (wanted,) = load(namespace, path, "client")
    name, args = wanted["metadata"]["name"], wanted["spec"]["containers"][0]["args"]
    length = seconds(args[args.index("--timeout") + 1])

    def frontends():
        return {p["metadata"]["uid"]: p for p in get("pods", "-n", namespace, "-l", f"app={VICTIM}")["items"]}

    def ended():
        return get("pod", name, "-n", namespace)["status"].get("phase") in ("Succeeded", "Failed")

    before = frontends()
    pod = create(namespace, path, "stress", problems)[name]
    if problems:
        return
    node = pod["spec"]["nodeName"]
    cpus, said = resources(wanted, pod, problems)
    result.update(pod=name, node=node, node_cpu=cpu(get("node", node)["status"]["capacity"]["cpu"]), **cpus)
    print(f"neighbor: on {node}, {said}", flush=True)

    poll(time.time() + length + END_TIMEOUT, ended, every=1)
    log = kubectl("logs", "-n", namespace, name, "-c", "stress", "--timestamps")
    result["log"] = [line.split(" ", 1)[1] for line in log.splitlines() if "metrc:" in line or "completed" in line]
    start = re.search(r"^(\S+) .*dispatching hogs: (\d+) cpu", log, flags=re.MULTILINE)
    end = re.search(r"^(\S+) .*successful run completed", log, flags=re.MULTILINE)
    # stressor, bogo ops, real time, usr time, sys time: what its threads ran, in seconds of CPU.
    used = re.search(r"metrc: \[\d+\] cpu +\d+ +([\d.]+) +([\d.]+) +([\d.]+)", log)
    if not (start and end and used):
        problems.append(f"the neighbor didn't get to its end: {why_not(get('pod', name, '-n', namespace))}")
        return
    real, user, system = map(float, used.groups())
    result.update(start=iso(when(start[1])), end=iso(when(end[1])), threads=int(start[2]), used_cpu=round((user + system) / real, 3))
    print(f"neighbor: from {result['start']} to {result['end']}, it used {result['used_cpu']:.2f} of the "
          f"{result['node_cpu']:g} CPUs of its node", flush=True)

    after, near = frontends(), [p for p in before.values() if p["spec"]["nodeName"] == node]
    result["victims"] = [p["metadata"]["name"] for p in near]
    # The rest of the shop that was there: how much of it shares the node changes from one deployment to the next.
    result["shop_on_its_node"] = sorted(p["metadata"]["name"] for p in get("pods", "-n", namespace)["items"]
                                        if p["spec"].get("nodeName") == node and p["metadata"]["name"] != name)
    if not near:
        problems.append(f"no pod of {VICTIM} on {node}: the neighbor had no one to bother")
    if before.keys() != after.keys() or any(restarts(after[u]) != restarts(before[u]) for u in before):
        problems.append(f"a pod of {VICTIM} was replaced or restarted while the neighbor was on")
    limit = result["limit_cpu"]
    low, high = (0.9 * limit, 1.1 * limit) if limit else (0.25 * result["node_cpu"], result["node_cpu"])
    if result["threads"] < result["node_cpu"]:
        problems.append(f"the neighbor ran {result['threads']} threads on a node of {result['node_cpu']:g} CPUs: there was always one free "
                        "for the others (fault 50)")
    if not low <= result["used_cpu"] <= high:
        problems.append(f"the neighbor used {result['used_cpu']:.2f} CPU, and not between {low:.2f} and {high:.2f}: it isn't the noise asked for")


def execute(namespace, pod, container, command):
    return kubectl("exec", "-n", namespace, pod, "-c", container, "--", *command)


def dropped(nodes):
    """The packets that a NetworkPolicy dropped on some nodes since their agents of Cilium started."""
    total = 0
    for agent in get("pods", "-n", "kube-system", "-l", "k8s-app=cilium")["items"]:
        if agent["spec"]["nodeName"] not in nodes:
            continue
        metrics = kubectl("get", "--raw", f"/api/v1/namespaces/kube-system/pods/{agent['metadata']['name']}:9962/proxy/metrics")
        total += sum(float(line.rsplit(" ", 1)[1]) for line in metrics.splitlines()
                     if line.startswith("cilium_drop_count_total") and 'reason="Policy denied"' in line)
    return int(total)


def denied(namespace, redis):
    """The connections that the proxy of redis-cart refused by identity; 0 without a proxy or a rule."""
    if "istio-proxy" not in containers(redis):
        return 0
    stats = execute(namespace, redis["metadata"]["name"], "istio-proxy", ["pilot-agent", "request", "GET", "stats"])
    return sum(int(n) for n in re.findall(r"^\S*rbac\.denied: (\d+)$", stats, flags=re.MULTILINE))


def attempt(namespace, pod, secret):
    """One pod asks redis-cart for the secret: what happened, in how long, and what it was told."""
    # Timed inside the pod, without what kubectl adds. redis-cli ends with 1 on any error, and timeout
    # with 143 if it had to cut it.
    script = (f"s=$(cut -d' ' -f1 /proc/uptime); timeout {ANSWER_TIMEOUT} redis-cli -h redis-cart HGET {CART} secret 2>&1; "
              "c=$?; echo; echo $c $s $(cut -d' ' -f1 /proc/uptime)")
    asked = time.time()
    *said, end = execute(namespace, pod, "tools", ["sh", "-c", script]).strip().splitlines()
    code, start, stop = end.split()
    said = " ".join(line.strip() for line in said if line.strip() and line.strip() != "Terminated")
    if said.strip('"') == secret:
        result = "in"
    elif code == "143":
        result, said = "out", f"no answer in {ANSWER_TIMEOUT} s"
    elif re.search(r"reset by peer|closed the connection|[Cc]onnection refused", said):
        result = "out"
    else:
        # A name that doesn't resolve, a tool that isn't there, an empty cart: nobody said no.
        result = "unknown"
    return {"pod": pod, "time": iso(asked), "result": result, "seconds": round(float(stop) - float(start), 2),
            "answer": "the cart" if result == "in" else said}


def intruder(namespace, path, result):
    """The three pods try to read a cart, in turns; who got in, and who stopped the others."""
    problems = result["problems"]
    redis = get("pods", "-n", namespace, "-l", "app=redis-cart")["items"][0]
    secret = secrets.token_hex(8)

    def ask_redis(*command):
        return execute(namespace, redis["metadata"]["name"], "server", ["redis-cli", *command]).strip()

    pods = create(namespace, path, "tools", problems)
    if problems:
        return
    nodes = {p["spec"]["nodeName"] for p in pods.values()} | {redis["spec"]["nodeName"]}
    result["pods"] = {name: p["spec"]["nodeName"] for name, p in pods.items()}
    result["redis"] = {"pod": redis["metadata"]["name"], "node": redis["spec"]["nodeName"]}
    ask_redis("HSET", CART, "secret", secret)
    ask_redis("EXPIRE", CART, "600")
    # The cart of the script is one of them.
    result["redis"]["carts"] = int(ask_redis("DBSIZE")) - 1
    quiet = dropped(nodes)
    for _ in range(12):
        time.sleep(SETTLE)
        if quiet == (quiet := dropped(nodes)):
            break
    else:
        problems.append("packets are being dropped on these nodes without anyone trying: whose they are can't be told")

    result["start"] = iso(time.time())
    attempts = result["attempts"] = []
    intruders = [name for name in pods if pods[name]["metadata"]["labels"]["app"] == "intruder"]
    (control,) = set(pods) - set(intruders)
    for _ in range(ROUNDS):
        for name in intruders:
            attempts.append(attempt(namespace, control, secret))
            before = dropped(nodes), denied(namespace, redis)
            attempts.append(attempt(namespace, name, secret))
            now = dropped(nodes), denied(namespace, redis)
            attempts[-1].update(packets_dropped=now[0] - before[0], refused_by_identity=now[1] - before[1])
    attempts.append(attempt(namespace, control, secret))
    result["end"] = iso(time.time())

    # The pods that tried are those that were created, and Redis is the one it was.
    for name, pod in pods.items():
        now = get("pod", name, "-n", namespace)
        if now["metadata"]["uid"] != pod["metadata"]["uid"] or not running(now, "tools"):
            problems.append(f"{name} stopped running while it tried")
    if ask_redis("HGET", CART, "secret").strip('"') != secret:
        problems.append("redis-cart no longer has the cart that they were asked for")
    ask_redis("DEL", CART)
    judge(result, control, intruders)


def judge(result, control, intruders):
    """How many attempts got in, who stopped the others, and whether each answer can be trusted."""
    problems, attempts = result["problems"], result["attempts"]
    failed = [a for a in attempts if a["pod"] == control and a["result"] != "in"]
    if failed:
        problems.append(f"{control}, which is allowed, didn't get in {len(failed)} times ({failed[0]['answer']}): redis-cart "
                        "or the way to it was broken, and the others prove nothing (fault 49)")
    result["summary"] = {}
    for name in intruders:
        tries = [a for a in attempts if a["pod"] == name]
        for a in tries:
            if a["result"] == "out":
                a["stopped_by"] = ("NetworkPolicy" if a["packets_dropped"] else
                                   "AuthorizationPolicy" if a["refused_by_identity"] else None)
        unknown = [a for a in tries if a["result"] == "unknown"]
        if unknown:
            problems.append(f"{name} got an answer that is neither a yes nor a no, {len(unknown)} times: {unknown[0]['answer']}")
        nobody = [a for a in tries if a["result"] == "out" and not a["stopped_by"]]
        if nobody:
            problems.append(f"{name} didn't get in {len(nobody)} times, and no layer of the security says it stopped it "
                            f"({nobody[0]['answer']}) (fault 49)")
        stopped = [a for a in tries if a["result"] == "out"]
        result["summary"][name] = {
            "attempts": len(tries), "in": sum(a["result"] == "in" for a in tries),
            "stopped_by": sorted({a["stopped_by"] for a in stopped if a["stopped_by"]}),
            "answers": sorted({a["answer"] for a in stopped}),
            "seconds": round(max((a["seconds"] for a in tries), default=0), 2)}
    result["summary"][control] = {"attempts": sum(a["pod"] == control for a in attempts),
                                  "in": sum(a["pod"] == control and a["result"] == "in" for a in attempts)}


def report(result):
    for name, s in result.get("summary", {}).items():
        line = f"{name}: read the carts in {s['in']} of {s['attempts']} attempts"
        if s.get("stopped_by") or s.get("answers"):
            line += f"; stopped by {', '.join(s['stopped_by']) or 'no layer of the security'}: {'; '.join(s['answers'])}"
            line += f" ({s['seconds']} s)"
        print(line)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("check", "run"):
        p = sub.add_parser(command)
        p.add_argument("namespace", help="the namespace of the scenario")
        p.add_argument("pods", help="the pods (isolation/e3-*.yaml)")
        if command == "run":
            p.add_argument("out", help="the directory of the run (results/<run>)")
            p.add_argument("--job", help="the Job of k6 whose start the time counts from; without it, now")
            p.add_argument("--after", type=float, default=0, help="seconds from then to its moment")
    args = parser.parse_args()
    # A pipeline that is cancelled sends SIGTERM: as Ctrl+C, so that the pods are deleted.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))

    result = {"namespace": args.namespace, "file": args.pods, "problems": []}
    problems = result["problems"]
    try:
        if args.command == "check":
            problems += check(args.namespace, args.pods)
        else:
            do = neighbor if is_neighbor(args.pods) else intruder
            result["kind"] = do.__name__
            if args.job:
                time.sleep(max(0, start_of(args.job) + args.after - time.time()))
            try:
                do(args.namespace, args.pods, result)
            finally:
                kubectl("delete", "-n", args.namespace, "-f", args.pods, "--ignore-not-found", "--timeout=60s", check=False)
                if pods := left():
                    problems.append(f"couldn't be deleted: {', '.join(pods)}")
    except RuntimeError as error:
        problems.append(str(error))
    if args.command == "run":
        (pathlib.Path(args.out) / "fault.json").write_text(json.dumps(result, indent=1) + "\n")
        report(result)
    for problem in problems:
        print(f"e3: NOT VALID: {problem}", file=sys.stderr)
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
