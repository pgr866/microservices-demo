#!/usr/bin/env python3
"""Put the intruder or the noisy neighbor of E3 in a scenario, and say whether the run is valid.

    python3 isolation/e3.py check <namespace> isolation/e3-intruder.yaml
    python3 isolation/e3.py run <namespace> isolation/e3-neighbor.yaml <dir> --job witness-a-1 --after 300

k6/run.sh calls it: check before the load, and run during it. README.md says what makes a run valid.

It writes <dir>/fault.json: when it was, what each pod got, and the problems. With any problem the run isn't valid, and
the exit code is 1.
"""
import argparse
import json
import pathlib
import re
import secrets
import signal
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "chaos"))
from inject import experiments, get, iso, kubectl, poll, ready, restarts, seconds, start_of, when  # noqa: E402

PART = "app.kubernetes.io/part-of=e3"
START_TIMEOUT = 120     # s for the pods to run: 2 to 5 with the image there
END_TIMEOUT = 30        # s past its length for the neighbor to end
ROUNDS = 5              # attempts of each intruder
ANSWER_TIMEOUT = 5      # s that each attempt waits for an answer
SETTLE = 5              # s without a packet dropped before the first attempt
CART = "cart:e3"        # a cart as those of cartservice, which no user has
VICTIM = "frontend"     # whom the neighbor is put next to


def load(namespace, path, dry_run):
    """The pods of a file: as it has them (client), or as the API server would create them (server)."""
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
    """The state of each container of a pod, by name. The proxy is one of the init containers."""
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
    """What is wrong and can be known before the load starts."""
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
        if is_neighbor(path):
            limit_of(load(namespace, path, "client")[0], admitted[0], problems)
    except RuntimeError as error:
        problems.append(f"{namespace} doesn't admit it: {error}")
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


def limit_of(wanted, pod, problems):
    """The limit of CPU that the neighbor got; None without one. It has to reserve what its file says."""
    asked = cpu(wanted["spec"]["containers"][0].get("resources", {}).get("requests", {}).get("cpu"))
    got = pod["spec"]["containers"][0].get("resources", {})
    reserved = cpu(got.get("requests", {}).get("cpu"))
    if not asked:
        problems.append("the file of the neighbor doesn't say what it reserves: in B and D the LimitRange would say it, and in A and C nobody")
    elif reserved != asked:
        problems.append(f"the neighbor reserves {reserved} CPU, and not the {asked} of its file")
    return cpu(got.get("limits", {}).get("cpu"))


def neighbor(namespace, path, result):
    """The noisy neighbor, from its start to its end: where it was and how much CPU it used."""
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
    node, limit = pod["spec"]["nodeName"], limit_of(wanted, pod, problems)
    cpus = cpu(get("node", node)["status"]["capacity"]["cpu"])
    result.update(node=node, node_cpu=cpus, limit_cpu=limit)
    print(f"neighbor: on {node}, with " + (f"a limit of {limit:g} CPU" if limit else "no limit"), flush=True)

    poll(time.time() + length + END_TIMEOUT, ended, every=1)
    log = kubectl("logs", "-n", namespace, name, "-c", "stress", "--timestamps")
    start = re.search(r"^(\S+) .*dispatching hogs: (\d+) cpu", log, flags=re.MULTILINE)
    end = re.search(r"^(\S+) .*successful run completed", log, flags=re.MULTILINE)
    # stressor, bogo ops, and then real, user and system time, in seconds.
    used = re.search(r"metrc: \[\d+\] cpu +\d+ +([\d.]+) +([\d.]+) +([\d.]+)", log)
    if not (start and end and used):
        problems.append(f"the neighbor didn't get to its end: {why_not(get('pod', name, '-n', namespace))}")
        return
    real, user, system = map(float, used.groups())
    threads, used = int(start[2]), round((user + system) / real, 3)
    result.update(start=iso(when(start[1])), end=iso(when(end[1])), used_cpu=used)
    print(f"neighbor: from {result['start']} to {result['end']}, it used {used:.2f} of the {cpus:g} CPUs of its node", flush=True)

    after, near = frontends(), [p for p in before.values() if p["spec"]["nodeName"] == node]
    result["victims"] = [p["metadata"]["name"] for p in near]
    # How much of the shop shares the node changes from one deployment to the next.
    result["shop_on_its_node"] = sorted(p["metadata"]["name"] for p in get("pods", "-n", namespace)["items"]
                                        if p["spec"].get("nodeName") == node and p["metadata"]["name"] != name)
    if not near:
        problems.append(f"no pod of {VICTIM} on {node}: the neighbor had no one to bother")
    if before.keys() != after.keys() or any(restarts(after[u]) != restarts(before[u]) for u in before):
        problems.append(f"a pod of {VICTIM} was replaced or restarted while the neighbor was on")
    if threads < cpus:
        problems.append(f"the neighbor ran {threads} threads on a node of {cpus:g} CPUs: there was always one free (fault 50)")
    # With a limit, all of it. Without one, what the others leave: at least a quarter of the node.
    low, high = (0.9 * limit, 1.1 * limit) if limit else (0.25 * cpus, cpus)
    if not low <= used <= high:
        problems.append(f"the neighbor used {used:.2f} CPU, and not between {low:.2f} and {high:.2f}: it isn't the noise asked for")


def execute(namespace, pod, container, command):
    return kubectl("exec", "-n", namespace, pod, "-c", container, "--", *command)


def dropped(nodes):
    """The packets that the NetworkPolicies have dropped on some nodes, as Cilium counts them."""
    total = 0
    for agent in get("pods", "-n", "kube-system", "-l", "k8s-app=cilium")["items"]:
        if agent["spec"]["nodeName"] not in nodes:
            continue
        metrics = kubectl("get", "--raw", f"/api/v1/namespaces/kube-system/pods/{agent['metadata']['name']}:9962/proxy/metrics")
        total += sum(float(line.rsplit(" ", 1)[1]) for line in metrics.splitlines()
                     if line.startswith("cilium_drop_count_total") and 'reason="Policy denied"' in line)
    return int(total)


def denied(namespace, redis):
    """The connections that the proxy of redis-cart has refused by identity."""
    if "istio-proxy" not in containers(redis):
        return 0
    stats = execute(namespace, redis["metadata"]["name"], "istio-proxy", ["pilot-agent", "request", "GET", "stats"])
    return sum(int(n) for n in re.findall(r"^\S*rbac\.denied: (\d+)$", stats, flags=re.MULTILINE))


def attempt(namespace, pod, secret):
    """One pod asks redis-cart for the secret: what happened, in how long, and what it was told."""
    # Timed inside the pod, without what kubectl adds. timeout ends with 143 if it had to cut it.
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
        # As a name that doesn't resolve: nobody said no.
        result = "unknown"
    return {"pod": pod, "time": iso(asked), "result": result, "seconds": round(float(stop) - float(start), 2),
            "answer": "the cart" if result == "in" else said}


def intruder(namespace, path, result):
    """The three pods try to read a cart, in turns: who got in, and who stopped the others."""
    problems = result["problems"]
    redis = get("pods", "-n", namespace, "-l", "app=redis-cart")["items"][0]
    secret = secrets.token_hex(8)

    def ask_redis(*command):
        return execute(namespace, redis["metadata"]["name"], "server", ["redis-cli", *command]).strip()

    pods = create(namespace, path, "tools", problems)
    if problems:
        return
    nodes = {p["spec"]["nodeName"] for p in pods.values()} | {redis["spec"]["nodeName"]}
    ask_redis("HSET", CART, "secret", secret)
    ask_redis("EXPIRE", CART, "600")
    quiet = dropped(nodes)
    for _ in range(12):
        time.sleep(SETTLE)
        if quiet == (quiet := dropped(nodes)):
            break
    else:
        problems.append("packets are being dropped on these nodes before anyone tries: whose they are can't be told")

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

    # They are the same pods, and Redis still has the cart.
    for name, pod in pods.items():
        now = get("pod", name, "-n", namespace)
        if now["metadata"]["uid"] != pod["metadata"]["uid"] or not running(now, "tools"):
            problems.append(f"{name} stopped running while it tried")
    if ask_redis("HGET", CART, "secret").strip('"') != secret:
        problems.append("redis-cart no longer has the cart that they were asked for")
    ask_redis("DEL", CART)
    judge(result, control, intruders)


def judge(result, control, intruders):
    """How many attempts got in, who stopped the others, and whether the answers can be trusted (fault 49)."""
    problems, attempts = result["problems"], result["attempts"]
    failed = [a for a in attempts if a["pod"] == control and a["result"] != "in"]
    if failed:
        problems.append(f"{control}, which is allowed, didn't get in {len(failed)} times ({failed[0]['answer']}): redis-cart "
                        "or the way to it was broken, and the others prove nothing")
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
        stopped = [a for a in tries if a["result"] == "out"]
        nobody = [a for a in stopped if not a["stopped_by"]]
        if nobody:
            problems.append(f"{name} didn't get in {len(nobody)} times, and no layer of the security says that it stopped it "
                            f"({nobody[0]['answer']})")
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
            p.add_argument("--job", help="the Job of k6 whose start the time counts from (now, without it)")
            p.add_argument("--after", type=float, default=0, help="seconds from then to the fault")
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
