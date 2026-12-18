#!/usr/bin/env python3
"""The demo of the autoscaler (HPA) of frontend: the same load in steps against scenario D, without it and with it.

Out of the experiment: no scenario of the campaign has an autoscaler (AGENTS.md, Task 9; ADR 0034). In kind, which has
metrics-server at rest (argocd/tools/templates/metrics-server.yaml), with a session open (argocd/session.sh start). See
README.md.

Two runs, each against D deployed from scratch by Argo CD (argocd/scenario.py up) and taken down at the end:

fixed       as git says, with its two pods of frontend: the control. Without it, what the autoscaler gives can't be told.
autoscaled  with the autoscaler of hpa-frontend.yaml; after the load, it waits for it to take the pods away again, which
            it does 5 min after the last reading that needed them, by default.

The load is the one of the calibration (k6/calibrate.js): steps of 2 min from 20 to 120 page loads a second, after a
warm-up at the first one, which ends at a step past saturation beyond doubt. Every 5 s this writes down what the autoscaler
read and asked for, and how many pods of frontend were ready (hpa.csv). At the end, per step, how many pods there were and
how long the slowest pages took (p95) in each run, and how long the autoscaler took to have one more pod ready.

It says yes or no to what has to be true for the demo to mean anything:

metrics     metrics-server answers, with the readings of every node: without it the autoscaler reads nothing, and says so
            only in its own status (fault 70).
fixed       without the autoscaler, frontend stayed at its two pods.
reads       the autoscaler read its metric at every reading, from its first one to the end of the load.
up          it added pods while the load went up, and never more than its maximum.
down        after the load it took them away, to its minimum, within 7 min.
k6          k6 sent what each step asked for, in both runs (fault 36).
scenario    D was what git says before each run, and still was after the fixed one; after the other, it differed only in the
            pods of frontend, which Argo CD sees, as that Deployment alone out of sync, and doesn't undo.

    python3 autoscaling/demo.py [--only fixed|autoscaled] [--rates 20,40,...] [--step 2m] [--warmup 3m] [--out DIR]

Results in <out>/<run>/: those of k6/run.sh, hpa.csv and demo.json; the comparison in <out>/demo.md (results/autoscaling
by default). Exit code 1 with a no, 2 if it couldn't go on. Only the standard library of Python, and kubectl on the cluster.
"""
import argparse
import contextlib
import csv
import json
import math
import os
import pathlib
import re
import signal
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "chaos"))
from inject import get, iso, kubectl, seconds, start_of  # noqa: E402

NAMESPACE = "boutique-d"
HPA = ROOT / "autoscaling/hpa-frontend.yaml"
RUNS = ("fixed", "autoscaled")
EVERY = 5               # s between two readings
FIRST_READING = 90      # s for the autoscaler to read its metric for the first time
DOWN = 7 * 60           # s after the load for it to take the pods away: its 5 min, and two of margin
# What the autoscaler does to D, as argocd/scenario.py check says it: nothing else may be different.
EXPECTED = (r"the application boutique-d is OutOfSync and Healthy: Argo CD gives no reason",
            r"frontend was changed \d+ times since it was created")
# How much the CPU limit braked each container, in the last minute of a step: the share of its periods of 100 ms in which
# it was stopped (observability/rules.yaml, ADR 0003). Those rules are written 30 s late, and this waits for them.
BRAKED = 'namespace_pod_container:cpu_throttled_periods:ratio_rate1m{namespace="boutique-d", container="server"}'
LATE = 30


class Stop(Exception):
    pass


def hpa_file():
    """What hpa-frontend.yaml asks for: its minimum and maximum, and the container and target of its metric."""
    text = HPA.read_text()
    found = lambda key, what: (m := re.search(rf"^\s*{key}: ({what})", text, re.MULTILINE)) and m[1]
    number = lambda key: int(n) if (n := found(key, r"\d+")) else None
    return {"min": number("minReplicas"), "max": number("maxReplicas"), "target": number("averageUtilization"),
            "container": found("container", r"\S+")}


def metrics():
    """Whether metrics-server answers, and with how many nodes: the problem, or None."""
    try:
        service = get("apiservice", "v1beta1.metrics.k8s.io")
    except RuntimeError:
        return "there is no metrics-server: the autoscaler would read nothing (fault 70)"
    if not any(c["type"] == "Available" and c["status"] == "True" for c in service.get("status", {}).get("conditions", [])):
        return "metrics-server doesn't answer the API server: the autoscaler would read nothing (fault 70)"
    nodes = json.loads(kubectl("get", "--raw", "/apis/metrics.k8s.io/v1beta1/nodes"))["items"]
    every = get("nodes")["items"]
    if len(nodes) < len(every):
        return f"metrics-server has readings of {len(nodes)} of the {len(every)} nodes: it can't read their kubelets"
    return None


def reading(now):
    """One line of hpa.csv: the pods of frontend, and what the autoscaler read and asked for, if there is one."""
    deployment = get("deployment", "frontend", "-n", NAMESPACE)
    row = {"time": iso(now), "unix": round(now, 3), "replicas": deployment["spec"].get("replicas", 1),
           "ready": deployment.get("status", {}).get("readyReplicas", 0),
           "desired": "", "utilization": "", "reads": "", "why": ""}
    for hpa in get("hpa", "-n", NAMESPACE)["items"]:
        status = hpa.get("status", {})
        active = next((c for c in status.get("conditions", []) if c["type"] == "ScalingActive"), {})
        current = [m.get("containerResource", m.get("resource", {})).get("current", {})
                   for m in status.get("currentMetrics") or []]
        row |= {"desired": status.get("desiredReplicas", ""),
                "utilization": current[0].get("averageUtilization", "") if current else "",
                "reads": active.get("status", ""), "why": active.get("reason", "")}
    return row


class Readings(threading.Thread):
    """Every EVERY s, a line, until told to stop."""

    def __init__(self):
        super().__init__(daemon=True)
        self.rows, self.done = [], threading.Event()

    def run(self):
        while not self.done.is_set():
            try:
                self.rows.append(reading(time.time()))
            except (RuntimeError, json.JSONDecodeError) as e:
                print(f"   a reading failed: {e}", file=sys.stderr)
            self.done.wait(EVERY)


def scenario(command):
    done = subprocess.run([sys.executable, ROOT / "argocd/scenario.py", command, NAMESPACE], text=True)
    if done.returncode:
        raise Stop(f"argocd/scenario.py {command} {NAMESPACE} ended with {done.returncode}")


def out_of_sync():
    """What Argo CD sees different from git in D: kind/name of each object."""
    app = get("application.argoproj.io", NAMESPACE, "-n", "argocd")
    return sorted(f"{r['kind']}/{r['name']}" for r in app.get("status", {}).get("resources", [])
                  if r.get("status") == "OutOfSync")


def one(run, args, out):
    """One run: D from scratch, the autoscaler if it is its turn, the load, and D down; what it saw."""
    folder = out / run
    result = {"run": run, "rates": args.rates, "step": args.step, "warmup": args.warmup}
    scenario("up")
    readings = Readings()
    try:
        if run == "autoscaled":
            kubectl("create", "-n", NAMESPACE, "-f", HPA)
            began = time.time()
            while (row := reading(time.time()))["reads"] != "True" and time.time() - began < FIRST_READING:
                time.sleep(EVERY)
            result["first_reading"] = round(time.time() - began, 1) if row["reads"] == "True" else None
        readings.start()
        env = os.environ | {"RATES": args.rates, "STEP": args.step, "STOP": "true", "WARMUP": args.warmup, "OUT": str(out)}
        k6 = subprocess.Popen(["bash", ROOT / "k6/run.sh", NAMESPACE, run, "calibration"], env=env)
        try:
            result["k6_start"] = start_of(f"calibration-{run}")
            result["ended"] = k6.wait()
        except BaseException:
            k6.send_signal(signal.SIGTERM)
            k6.wait()
            raise
        result["load_end"] = time.time()
        if run == "autoscaled":
            result["out_of_sync"] = out_of_sync()
            least = hpa_file()["min"]
            while time.time() - result["load_end"] < DOWN:
                last = readings.rows[-1] if readings.rows else {}
                if last.get("replicas") == least and last.get("ready") == least:
                    break
                time.sleep(EVERY)
    finally:
        readings.done.set()
        readings.join()
        if run == "autoscaled":
            kubectl("delete", "hpa", "frontend", "-n", NAMESPACE, "--ignore-not-found", check=False)
        scenario("down")
    result["readings"] = readings.rows
    summary = folder / "calibration-summary.json"
    result["summary"] = json.loads(summary.read_text()) if summary.exists() else None
    checked = folder / "scenario.json"
    result["problems"] = json.loads(checked.read_text())["problems"] if checked.exists() else None
    with (folder / "hpa.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, ["time", "unix", "replicas", "ready", "desired", "utilization", "reads", "why"])
        w.writeheader()
        w.writerows(readings.rows)
    (folder / "demo.json").write_text(json.dumps({k: v for k, v in result.items() if k != "readings"}, indent=1) + "\n")
    return result


@contextlib.contextmanager
def prometheus():
    """Its address, for as long as it is needed: a port-forward, as campaign/campaign.py."""
    forward = subprocess.Popen(["kubectl", "port-forward", "-n", "monitoring", "svc/kube-prometheus-stack-prometheus", ":9090"],
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    try:
        port = re.search(r"127\.0\.0\.1:(\d+)", forward.stdout.readline() or "")
        yield f"http://localhost:{port[1]}" if port else None
    finally:
        forward.terminate()


def braked(url, at):
    """At a moment, how much its limit braked frontend (the average of its pods), and which other service it braked most,
    by how much: what says where the shop was stopped."""
    ask = lambda expr: json.load(urllib.request.urlopen(f"{url}/api/v1/query?" + urllib.parse.urlencode(
        {"query": expr, "time": at}), timeout=30))["data"]["result"]
    try:
        front = ask("avg(" + BRAKED.replace("}", ', pod=~"frontend-.*"}') + ")")
        other = ask("topk(1, " + BRAKED.replace("}", ', pod!~"frontend-.*"}') + ")")
    except (OSError, ValueError, KeyError) as e:      # without Prometheus, the columns stay empty: the rest is said
        print(f"   Prometheus didn't answer: {e}", file=sys.stderr)
        return {"frontend": None, "other": None}
    service = lambda pod: re.sub(r"-[0-9a-f]{8,10}-[0-9a-z]{5}$", "", pod)
    return {"frontend": float(front[0]["value"][1]) if front else None,
            "other": (service(other[0]["metric"]["pod"]), float(other[0]["value"][1])) if other else None}


def steps(result, step, warmup, url=None):
    """Per step of the load: its rate, the p95 and failures of k6, the pods ready at its end and the most, the seconds from
    its start until one more pod was ready, if one was, and, with Prometheus, how much the limits braked at its end."""
    found = []
    summary = (result.get("summary") or {}).get("steps", [])
    rows = result.get("readings", [])
    for i, s in enumerate(summary):
        begin = result["k6_start"] + warmup + i * step
        inside = [r for r in rows if begin <= r["unix"] < begin + step]
        before = [r for r in rows if r["unix"] < begin]
        at_start = before[-1]["ready"] if before else (inside[0]["ready"] if inside else None)
        more = next((r["unix"] - begin for r in inside if at_start is not None and r["ready"] > at_start), None)
        found.append({"step": s["step"], "rate": s["rate"], "p95": s["p95"], "failed": s["failed"], "dropped": s["dropped"],
                      "pods": inside[-1]["ready"] if inside else None, "most": max((r["ready"] for r in inside), default=None),
                      "one_more": None if more is None else round(more),
                      **(braked(url, begin + step + LATE - 5) if url else {"frontend": None, "other": None})})
    return found


def judge(results, hpa, metrics_problem):
    """Each yes or no of the docstring, with what it saw."""
    said = []

    def say(name, ok, text):
        said.append({"check": name, "ok": ok, "said": text})

    say("metrics", metrics_problem is None, metrics_problem or "metrics-server answers, with the readings of every node")
    for run, result in results.items():
        summary = result.get("summary")
        if summary is None:
            say("k6", False, f"{run}: k6 left no summary: it didn't reach the end of the run")
        else:
            short = [f"{s['step']} ({s['dropped']:.0f})" for s in summary["steps"] if s["dropped"]]
            say("k6", not short, f"{run}: k6 dropped iterations at {', '.join(short)}: the shop didn't get the rate asked"
                if short else f"{run}: k6 sent every step, {len(summary['steps'])} of them")
        problems = result.get("problems")
        if problems is None:
            say("scenario", False, f"{run}: D wasn't checked after the run")
        elif run == "fixed":
            say("scenario", not problems, f"fixed: after the run, {'; '.join(problems)}" if problems
                else "fixed: D was what git says before and after")
        else:
            other = [p for p in problems if not any(re.fullmatch(e, p) for e in EXPECTED)]
            seen = result.get("out_of_sync")
            ok = not other and seen in (["Deployment/frontend"], [])
            say("scenario", ok, f"autoscaled: after the run, {'; '.join(other)}" if other else
                f"autoscaled: Argo CD saw {', '.join(seen) if seen else 'nothing'} out of sync, and nothing else" if seen is not None
                else "autoscaled: what Argo CD saw wasn't asked")
    rows = results.get("fixed", {}).get("readings")
    if rows is not None:
        moved = sorted({r["replicas"] for r in rows} | {r["ready"] for r in rows})
        say("fixed", moved == [2], f"without the autoscaler, frontend stayed at 2 pods in {len(rows)} readings"
            if moved == [2] else f"without the autoscaler, frontend had {moved} pods")
    if "autoscaled" in results:
        result = results["autoscaled"]
        rows = result.get("readings", [])
        during = [r for r in rows if r["unix"] <= result.get("load_end", math.inf)]
        dark = [r["time"] for r in during if r["reads"] != "True"]
        say("reads", bool(during) and not dark and result.get("first_reading") is not None,
            f"the autoscaler didn't read its metric at {len(dark)} of {len(during)} readings, the first at {dark[0]}: "
            f"{next(r['why'] for r in during if r['reads'] != 'True')}" if dark else
            "the autoscaler didn't read its metric in its first 90 s" if result.get("first_reading") is None else
            f"the autoscaler read its metric {result['first_reading']} s after it was created, and at every reading after")
        most = max((r["replicas"] for r in rows), default=0)
        say("up", hpa["min"] < most <= hpa["max"],
            f"the autoscaler took frontend to {most} pods, between its {hpa['min']} and {hpa['max']}"
            if hpa["min"] < most <= hpa["max"] else f"the autoscaler took frontend to {most} pods, "
            f"{'more than its maximum' if most > hpa['max'] else 'and never added one'}")
        after = [r for r in rows if r["unix"] > result.get("load_end", math.inf)]
        back = next((r for r in after if r["replicas"] == hpa["min"] and r["ready"] == hpa["min"]), None)
        say("down", back is not None, f"after the load, frontend was back to {hpa['min']} pods "
            f"{back['unix'] - result['load_end']:.0f} s later" if back else
            f"after the load, frontend wasn't back to {hpa['min']} pods within {DOWN // 60} min")
    return said


def report(results, said, step, warmup, out):
    """The comparison, a line per step, and each yes or no: on the screen and in demo.md."""
    lines = ["| step | page loads a second | without: pods | p95 | frontend braked | with: pods | p95 | frontend braked | "
             "one more pod after | most braked of the rest |", "|---|---|---|---|---|---|---|---|---|---|"]
    with prometheus() as url:
        time.sleep(LATE + 15)
        table = {run: {s["step"]: s for s in steps(r, step, warmup, url)} for run, r in results.items() if r.get("summary")}
    names = sorted({name for t in table.values() for name in t})

    def cell(run, name, key, how="{:.0f}"):
        value = table.get(run, {}).get(name, {}).get(key)
        return "" if value is None else how.format(value)
    share, other = "{:.0%}", lambda run, name: "" if not table.get(run, {}).get(name, {}).get("other") \
        else "{} {:.0%}".format(*table[run][name]["other"])
    for name in names:
        rate = next(t[name]["rate"] for t in table.values() if name in t)
        lines.append(f"| {name} | {rate} | {cell('fixed', name, 'most')} | {cell('fixed', name, 'p95', '{:.0f} ms')} | "
                     f"{cell('fixed', name, 'frontend', share)} | {cell('autoscaled', name, 'most')} | "
                     f"{cell('autoscaled', name, 'p95', '{:.0f} ms')} | {cell('autoscaled', name, 'frontend', share)} | "
                     f"{cell('autoscaled', name, 'one_more', '{:.0f} s')} | {other('autoscaled', name)} |")
    for run, r in results.items():
        if r.get("summary"):
            lines.append(f"\n{run}: saturation at {r['summary']['saturation']} page loads a second ({r['summary']['reason']})")
    lines.append("")
    lines += [f"- {'yes' if s['ok'] else 'NO '} {s['check']}: {s['said']}" for s in said]
    text = "\n".join(lines) + "\n"
    print(text)
    (out / "demo.md").write_text(text)
    (out / "steps.json").write_text(json.dumps(table, indent=1) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--only", choices=RUNS)
    parser.add_argument("--rates", default="20,40,60,80,100,120")
    parser.add_argument("--step", default="2m")
    parser.add_argument("--warmup", default="3m")
    parser.add_argument("--out", type=pathlib.Path, default=ROOT / "results/autoscaling")
    args = parser.parse_args()
    sys.stdout.reconfigure(line_buffering=True)     # its lines among those of the scripts it runs, in order
    args.out.mkdir(parents=True, exist_ok=True)
    try:
        problem = metrics()
        results = {}
        if problem is None:
            for run in [args.only] if args.only else RUNS:
                print(f"== {run}: D from scratch, {'with' if run == 'autoscaled' else 'without'} the autoscaler")
                results[run] = one(run, args, args.out)
    except (Stop, RuntimeError) as e:
        print(f"STOPPED: {e}", file=sys.stderr)
        sys.exit(2)
    said = judge(results, hpa_file(), problem)
    report(results, said, seconds(args.step), seconds(args.warmup), args.out)
    sys.exit(0 if all(s["ok"] for s in said) else 1)


if __name__ == "__main__":
    main()
