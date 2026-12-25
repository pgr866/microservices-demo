#!/usr/bin/env python3
"""Provoke a fault with Chaos Mesh during a run, and say whether it happened.

    python3 chaos/inject.py check <namespace> <experiment.yaml>
    python3 chaos/inject.py run <namespace> <experiment.yaml> <dir> --job witness-a-1 --after 300

k6/run.sh calls it: check before the load, and run during it. For kubectl an experiment is "created" even if it
does nothing, or too much, so this looks at what really happened (faults 39 to 42).

It writes <dir>/fault.json: which pod, when it started and ended, the new pods and the problems. With any problem
the run isn't valid, and the exit code is 1.
"""
import argparse
import datetime
import json
import pathlib
import re
import signal
import subprocess
import sys
import time

CHAOS_MESH = "chaos-mesh"
CONTROLLER = "app.kubernetes.io/component=controller-manager"
AGENT = "app.kubernetes.io/component=chaos-daemon"
INJECT_TIMEOUT = 15     # s for the fault to reach every pod: it takes 1 s or less
RECOVER_TIMEOUT = 30    # s past its duration for the fault to be off every pod
READY_TIMEOUT = 180     # s for the pod that replaces a killed one to be ready
LOG_TIMEOUT = 5         # s for the log of the controller to say it


def kubectl(*args, check=True):
    done = subprocess.run(["kubectl", *args], capture_output=True, text=True)
    if check and done.returncode:
        raise RuntimeError(f"kubectl {' '.join(args[:4])}: {done.stderr.strip()}")
    return done.stdout


def get(*args):
    return json.loads(kubectl("get", *args, "-o", "json"))


def when(text):
    return datetime.datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()


def iso(t):
    text = datetime.datetime.fromtimestamp(t, datetime.timezone.utc).isoformat(timespec="milliseconds")
    return text.replace("+00:00", "Z")


def seconds(text):
    """90s or 1m30s, in seconds."""
    units = {"h": 3600, "m": 60, "s": 1, "ms": 0.001}
    return sum(float(n) * units[u] for n, u in re.findall(r"([\d.]+)(ms|h|m|s)", text))


def poll(deadline, what, every=0.5):
    """Calls what() until it gives something true or the time is up; the last answer."""
    while not (answer := what()) and time.time() < deadline:
        time.sleep(every)
    return answer


def condition(obj, name):
    return any(c["type"] == name and c["status"] == "True"
               for c in obj.get("status", {}).get("conditions", []))


def ready(pod):
    return condition(pod, "Ready") and "deletionTimestamp" not in pod["metadata"]


def ready_since(pod):
    return next((c["lastTransitionTime"] for c in pod["status"].get("conditions", [])
                 if c["type"] == "Ready" and c["status"] == "True"), None)


def restarts(pod):
    statuses = pod["status"].get("containerStatuses", []) + pod["status"].get("initContainerStatuses", [])
    return sum(c["restartCount"] for c in statuses)


def start_of(job):
    """When the k6 container of a Job started."""
    deadline = time.time() + 180
    while time.time() < deadline:
        for pod in get("pods", "-n", "k6", "-l", f"job-name={job}")["items"]:
            for c in pod["status"].get("containerStatuses", []):
                if c["name"] == "k6" and "running" in c["state"]:
                    return when(c["state"]["running"]["startedAt"])
        time.sleep(1)
    raise RuntimeError(f"k6 of {job} didn't start in 180 s")


def experiments():
    """Those that there are in the cluster, of the two kinds that are used."""
    return [f"{o['kind']} {o['metadata']['namespace']}/{o['metadata']['name']}"
            for o in get("podchaos,networkchaos", "-A")["items"]]


def read(namespace, path):
    """An experiment as the API server reads it, without creating it."""
    return json.loads(kubectl("create", "-n", namespace, "-f", path, "--dry-run=server", "-o", "json"))["spec"]


def selected(namespace, selector):
    """The pods that a selector of an experiment picks."""
    labels = [f"{k}={v}" for k, v in selector.get("labelSelectors", {}).items()]
    labels += [f"{e['key']} in ({','.join(e['values'])})" for e in selector.get("expressionSelectors", [])
               if e["operator"] == "In"]
    return get("pods", "-n", namespace, "-l", ",".join(labels))["items"]


def check(namespace, path):
    """What is wrong and can be known before the load starts."""
    problems = []
    if left := experiments():
        problems.append(f"an experiment is still there, it may act at any moment: {', '.join(left)}")
    if not any(ready(p) for p in get("pods", "-n", CHAOS_MESH, "-l", CONTROLLER)["items"]):
        problems.append("the controller of Chaos Mesh isn't ready")
    annotations = get("namespace", namespace)["metadata"].get("annotations", {})
    if annotations.get("chaos-mesh.org/inject") != "enabled":
        problems.append(f"namespace {namespace} isn't open to Chaos Mesh (kustomize/components/chaos)")
    nodes = {p["spec"].get("nodeName") for p in get("pods", "-n", namespace)["items"]}
    agents = {p["spec"].get("nodeName") for p in get("pods", "-n", CHAOS_MESH, "-l", AGENT)["items"] if ready(p)}
    if nodes - agents:
        problems.append(f"no agent of Chaos Mesh on {', '.join(sorted(map(str, nodes - agents)))}")
    if problems:
        return problems
    spec = read(namespace, path)
    for name, part in (("selector", spec), ("target", spec.get("target"))):
        if part is None:
            continue
        pods = selected(namespace, part["selector"])
        if not pods or not all(ready(p) for p in pods):
            problems.append(f"the {name} of the experiment picks {len(pods)} pods in {namespace}, "
                            f"{sum(map(ready, pods))} ready")
    return problems


def moments(namespace, obj, operation):
    """When the controller did something for the experiment, from its log, to the millisecond."""
    def said():
        log = kubectl("logs", "-n", CHAOS_MESH, "-l", CONTROLLER, "--tail=-1",
                      f"--since-time={obj['metadata']['creationTimestamp']}", check=False)
        found = []
        for line in log.splitlines():
            if f"\t{operation}\t" in line:
                fields = json.loads(line.rsplit("\t", 1)[1])
                if (fields.get("namespace"), fields.get("name")) == (namespace, obj["metadata"]["name"]):
                    found.append(when(line.split("\t", 1)[0]))
        return sorted(found)

    found = poll(time.time() + LOG_TIMEOUT, said)
    if not found:
        raise RuntimeError(f"the log of the controller of Chaos Mesh doesn't say «{operation}»: no way to know when")
    return found


def records(obj):
    return obj.get("status", {}).get("experiment", {}).get("containerRecords", [])


def why_not(obj):
    """Why an experiment didn't reach its pods, as far as Chaos Mesh says."""
    if not condition(obj, "Selected"):
        return "its selector picked no pod"
    messages = {e["message"] for r in records(obj) for e in r.get("events", []) if e.get("message")}
    return "; ".join(sorted(messages)) or "Chaos Mesh gives no reason"


def inject(namespace, path, at, result):
    """Create the experiment at its moment, follow it and delete it; what happened, in result."""
    problems = result["problems"]
    if (late := time.time() - at) > 0:
        problems.append(f"the moment of the fault had gone by {late:.0f} s before")
    selector = read(namespace, path)["selector"]
    time.sleep(max(0, at - time.time()))
    before = {p["metadata"]["name"]: p for p in selected(namespace, selector)}
    # create, never apply: with an experiment that is already there, apply does nothing and says "configured".
    obj = json.loads(kubectl("create", "-n", namespace, "-f", path, "-o", "json"))
    name, kind = obj["metadata"]["name"], f"{obj['kind'].lower()}.chaos-mesh.org"
    try:
        result.update(kind=obj["kind"], name=name, action=obj["spec"]["action"], duration=obj["spec"].get("duration"))
        print(f"fault: {obj['kind']} {name} created in {namespace}", flush=True)
        current = lambda: get(kind, name, "-n", namespace)

        reached = poll(time.time() + INJECT_TIMEOUT, lambda: condition(current(), "AllInjected"))
        obj = current()
        targets = result["pods"] = [r["id"].split("/", 1)[1] for r in records(obj) if r["selectorKey"] == "."]
        if not reached:
            problems.append(f"the fault didn't reach its pods in {INJECT_TIMEOUT} s: {why_not(obj)}")
            return
        started = moments(namespace, obj, "apply chaos")
        result["start"] = iso(started[0])
        print(f"fault: started {result['start']} on {', '.join(targets)}", flush=True)

        if not result["duration"]:
            if len(started) > len(targets):
                problems.append(f"{len(started)} pods killed for an experiment of {len(targets)} (fault 40)")
            result["new_pods"] = replaced(namespace, selector, before, targets, problems)
        elif follow(namespace, obj, before, targets, current, problems):
            result["end"] = iso(moments(namespace, obj, "recover chaos")[-1])
            print(f"fault: ended {result['end']}", flush=True)
    finally:
        kubectl("delete", kind, name, "-n", namespace, "--ignore-not-found", "--timeout=60s", check=False)
        if kubectl("get", kind, name, "-n", namespace, "--ignore-not-found", "-o", "name"):
            problems.append(f"{name} couldn't be deleted: its fault may still be on (fault 42)")


def follow(namespace, obj, before, targets, current, problems):
    """Until a fault with a duration is over; whether it was, on time. Its pods have to stay as they were."""
    end = when(obj["metadata"]["creationTimestamp"]) + seconds(obj["spec"]["duration"])
    changed = set()

    def over():
        pods = {p["metadata"]["name"]: p for p in selected(namespace, obj["spec"]["selector"])}
        if condition(current(), "AllRecovered"):
            return True
        for name in targets:
            pod = pods.get(name)
            if name not in changed and (
                    pod is None or not ready(pod) or restarts(pod) != restarts(before[name])):
                changed.add(name)
                problems.append(f"{name} stopped being ready or was restarted {end - time.time():.0f} s before "
                                "the end of the fault: Kubernetes saw it, so it wasn't a gray failure (fault 41)")
        return False

    recovered = poll(end + RECOVER_TIMEOUT, over, every=2)
    if not recovered:
        problems.append(f"the fault was still on {RECOVER_TIMEOUT} s after its duration (fault 42)")
    return recovered


def replaced(namespace, selector, before, targets, problems):
    """The pods that took the place of those killed: when each was created and ready."""
    def new():
        pods = [p for p in selected(namespace, selector) if p["metadata"]["name"] not in before]
        return pods if len(pods) >= len(targets) and all(map(ready, pods)) else None

    pods = poll(time.time() + READY_TIMEOUT, new) or []
    if len(pods) != len(targets):
        problems.append(f"{len(targets)} pods killed and {len(pods)} new ones ready in {READY_TIMEOUT} s")
    return [{"pod": p["metadata"]["name"], "created": p["metadata"]["creationTimestamp"], "ready": ready_since(p)}
            for p in pods]


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("check", "run"):
        p = sub.add_parser(command)
        p.add_argument("namespace", help="the namespace of the scenario")
        p.add_argument("experiment", help="the experiment (chaos/*.yaml)")
        if command == "run":
            p.add_argument("out", help="the directory of the run (results/<run>)")
            p.add_argument("--job", required=True, help="the Job of k6 whose start the time counts from")
            p.add_argument("--after", type=float, required=True, help="seconds from then to the fault")
    args = parser.parse_args()
    # A pipeline that is cancelled sends SIGTERM: as Ctrl+C, so that the experiment is deleted.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))

    result = {"namespace": args.namespace, "file": args.experiment, "problems": []}
    try:
        if args.command == "check":
            result["problems"] += check(args.namespace, args.experiment)
        else:
            inject(args.namespace, args.experiment, start_of(args.job) + args.after, result)
    except RuntimeError as error:
        result["problems"].append(str(error))
    if args.command == "run":
        (pathlib.Path(args.out) / "fault.json").write_text(json.dumps(result, indent=1) + "\n")
    for problem in result["problems"]:
        print(f"fault: NOT VALID: {problem}", file=sys.stderr)
    sys.exit(1 if result["problems"] else 0)


if __name__ == "__main__":
    main()
