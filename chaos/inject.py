#!/usr/bin/env python3
"""Provoke a fault with Chaos Mesh during a run, and write down when it was and what happened.

    python3 chaos/inject.py boutique-a chaos/e2-pod-kill.yaml results/a-1 witness-a-1 300

The last two are the Job of k6 whose start counts, and the seconds from then to the fault. k6/run.sh calls it.

For kubectl an experiment is "created" even if it does nothing (fault 39). So the run only counts if Chaos Mesh says that it
reached its pod and that it ended, and if Kubernetes did what it had to: a new pod after a pod-kill, and nothing during a gray
failure (fault 41). It writes <dir>/fault.json; with a problem in it the run isn't valid, and the exit code is 1.
"""
import datetime
import json
import pathlib
import re
import signal
import subprocess
import sys
import time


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


def wait(limit, what, problem, every=0.5):
    """Calls what() until it gives something true; if the time is up, that is the problem."""
    deadline = time.time() + limit
    while not (answer := what()):
        if time.time() > deadline:
            raise RuntimeError(f"{problem} in {limit:.0f} s")
        time.sleep(every)
    return answer


def true_since(obj, condition):
    """Since when an object is in a condition, as Ready; None if it isn't."""
    return next((c.get("lastTransitionTime", "always") for c in obj.get("status", {}).get("conditions", [])
                 if c["type"] == condition and c["status"] == "True"), None)


def wait_for_the_moment(job, after):
    """Some seconds after the k6 container of a Job started."""
    def started():
        for pod in get("pods", "-n", "k6", "-l", f"job-name={job}")["items"]:
            for c in pod["status"].get("containerStatuses", []):
                if c["name"] == "k6" and "running" in c["state"]:
                    return when(c["state"]["running"]["startedAt"])

    time.sleep(max(0, wait(180, started, f"k6 of {job} didn't start") + float(after) - time.time()))


def moments(obj, operation):
    """When Chaos Mesh did something for an experiment, from the log of its controller, which says it to the millisecond."""
    def said():
        log = kubectl("logs", "-n", "chaos-mesh", "-l", "app.kubernetes.io/component=controller-manager", "--tail=-1",
                      f"--since-time={obj['metadata']['creationTimestamp']}")
        return sorted(iso(when(line.split("\t", 1)[0])) for line in log.splitlines()
                      if f"\t{operation}\t" in line and json.loads(line.rsplit("\t", 1)[1]).get("name") == obj["metadata"]["name"])

    return wait(5, said, f"the log of Chaos Mesh doesn't say «{operation}»")


def inject(namespace, path, result):
    # create, never apply: with an experiment that is already there, apply does nothing.
    obj = json.loads(kubectl("create", "-n", namespace, "-f", path, "-o", "json"))
    kind, name, created = f"{obj['kind']}.chaos-mesh.org", obj["metadata"]["name"], obj["metadata"]["creationTimestamp"]
    label = ",".join(f"{k}={v}" for k, v in obj["spec"]["selector"]["labelSelectors"].items())
    is_so = lambda condition: true_since(get(kind, name, "-n", namespace), condition)
    try:
        wait(15, lambda: is_so("AllInjected"), "the fault didn't reach its pod")
        records = get(kind, name, "-n", namespace)["status"]["experiment"]["containerRecords"]
        result["pods"] = [r["id"].split("/")[1] for r in records if r["selectorKey"] == "."]
        result["start"] = moments(obj, "apply chaos")[0]
        print(f"fault: {name} at {result['start']} on {', '.join(result['pods'])}", flush=True)

        if duration := obj["spec"].get("duration"):
            result["duration"] = duration
            wait(seconds(duration) + 30, lambda: is_so("AllRecovered"), "the fault didn't end", every=2)
            result["end"] = moments(obj, "recover chaos")[-1]
            for pod in result["pods"]:
                since = true_since(get("pod", pod, "-n", namespace), "Ready")
                if not since or since > result["start"]:
                    raise RuntimeError(f"{pod} stopped being ready: Kubernetes saw the fault, so it wasn't a gray failure")
        else:
            def new_pods():
                return [{"pod": p["metadata"]["name"], "ready": true_since(p, "Ready")}
                        for p in get("pods", "-n", namespace, "-l", label)["items"]
                        if p["metadata"]["creationTimestamp"] >= created and true_since(p, "Ready")]
            result["new_pods"] = wait(180, new_pods, "there is no new pod ready")
    finally:
        kubectl("delete", kind, name, "-n", namespace, "--timeout=60s")


def run(do, namespace, path, out, *moment_of_it):
    """Does it at its moment, and writes down what happened. e3.py uses it too."""
    # A pipeline that is cancelled sends SIGTERM: as Ctrl+C, so that what was created is deleted.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    result = {"namespace": namespace, "file": path, "problems": []}
    try:
        if moment_of_it:
            wait_for_the_moment(*moment_of_it)
        do(namespace, path, result)
    except RuntimeError as problem:
        result["problems"].append(str(problem))
        print(f"NOT VALID: {problem}", file=sys.stderr)
    (pathlib.Path(out) / "fault.json").write_text(json.dumps(result, indent=1) + "\n")
    sys.exit(1 if result["problems"] else 0)


if __name__ == "__main__":
    run(inject, *sys.argv[1:])
