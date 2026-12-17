#!/usr/bin/env python3
"""Whether each run of a campaign counts, its numbers, and the index of what there is and what is missing.

campaign.py calls it after each run, and for its command index. Everything is read again from the files of each
run, each time: nothing is written by hand, nothing is added up along the way, and a run that was deleted, cut or
never made can't hide, since the plan says which ones there have to be.

A run counts if none of these is wrong with it, and none of them looks at its number (ADR 0011):

- It got to its end, and k6/run.sh ended well: the scenario was what git says, before and after, and the fault
  was the one asked for.
- k6 ended well and sent all it was asked to.
- It is the run that its directory says: its name, its scenario, its rate, its fault, its commit, and the pages of
  the witness are of its time. Two runs whose times overlap are both wrong.
- Prometheus has it whole, without holes.
- In kind, the machine was quiet: what isn't the cluster used no more CPU than the plan says, and there was memory.

It writes, in results/<plan>/:

    index.csv       a row for each attempt of each run, and one for each run that is missing: what it was, when,
                    the commit it measured, whether it counts, why not, and its main number
    measures.csv    every number of the runs that count, one a row, with the factors of its scenario: what the
                    analysis reads. inf is a number worse than any that could be measured; empty, one that is missing

Only the standard library of Python.
"""
import csv
import json
import math
import pathlib
import re
import statistics
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
for folder in ("chaos", "k6"):
    sys.path.insert(0, str(ROOT / folder))
import slowdown  # noqa: E402
from inject import seconds, when  # noqa: E402

WHOLE = 0.9             # share of the time of a run in which Prometheus has to have every reading
SETTLE = 30             # s of each step of E1 that are left out (k6/calibrate.js)
# The mesh, the security and the resilience of each scenario.
FACTORS = {"a0": (0, 0, 0), "a": (1, 0, 0), "b": (1, 1, 0), "c": (1, 0, 1), "d": (1, 1, 1), "c-prime": (1, 0, 1)}
# The main number of each experiment: the one that its ADR fixed, with its unit.
NUMBERS = {
    "ref": ("load_p95_ms", "ms, slowest pages"),
    "e1": ("p95_ms", "ms, slowest pages at the rate of the campaign"),              # ADR 0012
    "e2": ("served_again_s", "s until the user is served again"),                   # ADR 0005
    "e2b": ("failed_while_on", "of the purchases failed while it was on"),          # ADR 0007
    "e3i": ("got_in", "of the attempts got in"),
    "e3n": ("times_slower_p95", "times slower the slowest pages"),                  # ADR 0010
}
INDEX = ["position", "run", "experiment", "scenario", "session", "round", "attempt", "status", "start", "minutes", "commit", "number", "unit",
         "why", "directory"]
MEASURES = ["session", "round", "position", "run", "experiment", "scenario", "mesh", "security", "resilience", "measure", "step", "value"]


def load(path):
    return json.loads(path.read_text()) if path.exists() else {}


def rows(path):
    if not path.exists():
        return []
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def series(where, rule):
    """What Prometheus has of a rule, for this run: its labels, the time and the value."""
    out = rows(where / "prometheus" / f"{rule.replace(':', '__')}.csv")
    for r in out:
        r["unix"], r["value"] = float(r["unix"]), float(r["value"])
    return out


def within(points, since, until):
    return [p for p in points if since <= p["unix"] <= until]


def total(points):
    """The mean over time of the sum of the series that there are at each moment."""
    at = {}
    for p in points:
        at[p["unix"]] = at.get(p["unix"], 0) + p["value"]
    return statistics.fmean(at.values()) if at else None


def rounded(value, digits):
    return None if value is None else round(value, digits)


def worst(value, censored):
    """A number that a valid run couldn't give because it was worse than any that could be measured: infinite, and not
    empty, which is a number that is missing. The witness never served again within the run, or the slowest pages of a
    stretch had more than 5 % failed. Dropped, the worst run of a scenario would make it look better (ADR 0032)."""
    return math.inf if value is None and censored else value


# Whether it counts

def judge(where, plan, cell):
    """A run: whether it counts, why not, and its numbers."""
    began, done, ran, said = (load(where / f) for f in ("attempt.json", "done.json", "run.json", "scenario.json"))
    verdict = {"run": where.name, "cell": cell, "attempt": began.get("attempt"), "start": ran.get("start") or began.get("deploy"),
               "end": ran.get("end") or done.get("end"), "commit": said.get("commit") or began.get("commit"), "measures": {}, "number": None,
               "unread": ""}
    if not done:
        return {**verdict, "valid": False, "status": "cut", "problems": ["it was cut before its end"]}
    problems = []
    if done["exit"]:
        log = (where / "output.txt").read_text().splitlines()
        wrong = [re.sub(r"^.*NOT VALID: ", "", line) for line in log if "NOT VALID" in line and "k6 dropped" not in line]
        problems += wrong or [f"k6/run.sh ended with {done['exit']}: {(log or ['nothing said'])[-1]}"]
    if not ran:
        return {**verdict, "valid": False, "status": "not valid", "problems": problems or ["k6/run.sh left nothing"]}
    problems += identity(where, plan, cell, began, ran, said) + sent(where, cell, ran) + whole(where, cell, ran) + machine(where, plan)
    if not problems:
        # A number that can't be read is a mistake of whoever reads it, here, and no reason to repeat the run: its
        # files are what they are, and will give it once this is right.
        try:
            verdict["measures"] = measures(where, plan, cell)
            verdict["number"] = verdict["measures"].get(NUMBERS[cell["experiment"]][0])
        except Exception as error:
            verdict["unread"] = f"its number can't be read: {error!r}"
    return {**verdict, "valid": not problems, "status": "not valid" if problems else "valid", "problems": problems}


def identity(where, plan, cell, began, ran, said):
    """It is the run that its directory says, and not another one put there."""
    wanted = {"run": where.name, "namespace": f"boutique-{cell['scenario']}", "fault": cell.get("fault", "")}
    if not cell.get("steps") and "intruder" not in cell.get("fault", ""):
        wanted |= {"rates": {"load": plan["load"]["rate"], "witness": plan["load"]["witness"]}, "warmup": plan["load"]["warmup"],
                   "duration": plan["load"]["duration"]}
    out = [f"its files are of another run: {k} is {ran.get(k)!r}, and not {v!r}" for k, v in wanted.items() if ran.get(k) != v]
    if said.get("commit") != began["commit"]:
        out.append(f"it measured the commit {str(said.get('commit'))[:8]}, and the campaign is at {began['commit'][:8]}")
    pages = rows(where / "witness-requests.csv")
    if pages and ran.get("end"):
        first, last = (int(pages[i]["unix_ms"]) / 1000 for i in (0, -1))
        if not when(ran["start"]) <= first <= last <= when(ran["end"]):
            out.append("the pages of its witness aren't of its time")
    return out


def sent(where, cell, ran):
    """k6 got to its end and sent what it was asked to (fault 36)."""
    out = []
    for role in ran.get("rates", {}):
        state, summary = load(where / f"{role}.state"), load(where / f"{role}-summary.json")
        if state.get("exitCode") != 0 or not summary:
            out.append(f"k6 ({role}) didn't get to its end: {state.get('reason')}, exit code {state.get('exitCode')}")
            continue
        lost = sum(v.get("count", 0) for k, v in summary["metrics"].items()
                   if k.startswith("dropped_iterations{scenario:") and "warmup" not in k)
        if lost:
            out.append(f"k6 ({role}) didn't send {lost:.0f} of what it was asked to")
    return out


def whole(where, cell, ran):
    """What Prometheus has of it has no holes. A curve doesn't show them: where there is no reading, Prometheus
    answers with the last one for up to 5 min. So the readings themselves are counted, 4 a minute."""
    if not (where / "prometheus/manifest.json").exists():
        return ["what Prometheus has of it wasn't exported"]
    if not (ran.get("end") and ran.get("rates")):
        return []           # the intruder has no load, ends before there is a minute of it, and its answer is in its file
    # The first minute of k6 is still being counted, and its last seconds too.
    begin, end = when(ran["start"]) + 75, when(ran["end"]) - 30
    out, counts = [], {"its containers": within(series(where, "recorded_containers"), begin, end)}
    for role in ran.get("rates", {}):
        counts[f"k6 ({role})"] = [p for p in within(series(where, "recorded_k6"), begin, end) if p["role"] == role]
    for what, points in counts.items():
        good, expected = sum(p["value"] >= 3 for p in points), max(1, int((end - begin) / 15))
        if good < WHOLE * expected:
            out.append(f"Prometheus is missing readings of {what}: it has them {100 * good / expected:.0f} % of the time")
    return out


def machine(where, plan):
    """The machine of kind was quiet (fault 52)."""
    limits, samples = plan.get("machine"), rows(where / "machine.csv")
    if not limits:
        return []
    if not samples:
        return ["nobody looked at the machine while it lasted"]
    desktop, free = statistics.fmean(float(s["desktop_cpu"]) for s in samples), min(int(s["free_mib"]) for s in samples)
    out = []
    if desktop > limits["desktop_cpu"]:
        out.append(f"something outside the cluster used {desktop:.2f} CPU, over the {limits['desktop_cpu']} of the plan (fault 52)")
    if free < limits["free_mib"]:
        out.append(f"the machine had {free} MiB left, under the {limits['free_mib']} of the plan (fault 52)")
    return out


# Its numbers

def measures(where, plan, cell):
    """Every number of a run, by name; those of each step of E1, as name@rate."""
    out = {"e1": steps, "e3i": intruder}.get(cell["experiment"], with_load)(where, plan, cell)
    samples = rows(where / "machine.csv")
    if samples:
        out["desktop_cpu"] = round(statistics.fmean(float(s["desktop_cpu"]) for s in samples), 2)
        out["machine_free_mib"] = min(int(s["free_mib"]) for s in samples)
        out["machine_mhz"] = round(statistics.fmean(float(s["mhz"] or 0) for s in samples))
    memory = {}
    for p in series(where, "platform_memory_bytes"):
        for name, pod, container in (("apiserver", "kube-apiserver", "kube-apiserver"), ("prometheus", "prometheus-", "prometheus"),
                                     ("istiod", "istiod", "discovery"), ("argocd", "argocd-application", "application-controller")):
            if p["pod"].startswith(pod) and p["container"] == container:
                memory[name] = max(memory.get(name, 0), p["value"])
    out |= {f"{k}_mib": round(v / 2**20) for k, v in memory.items()}
    if held := series(where, "prometheus_series"):
        out["prometheus_series"] = int(max(p["value"] for p in held))
    out["deploy_s"] = load(where / "attempt.json")["deploy_s"]
    return out


def consumption(where, since, until, pages):
    """The CPU of the whole scenario, of its apps and of its proxies, also for each page; what the limit stopped."""
    used = within(series(where, "namespace_pod_container:cpu_usage_seconds:rate1m"), since, until)
    if not used:            # a stretch shorter than what the rule needs, in a plan of the lab
        return {}
    out = {"cpu_app": total([p for p in used if p["container"] != "istio-proxy"]),
           "cpu_proxies": total([p for p in used if p["container"] == "istio-proxy"]) or 0.0}
    out["cpu"] = out["cpu_app"] + out["cpu_proxies"]
    out["cpu_ms_per_page"] = 1000 * out["cpu"] / pages
    stopped = {}
    for p in within(series(where, "namespace_pod_container:cpu_throttled_periods:ratio_rate1m"), since, until):
        stopped.setdefault((p["pod"], p["container"]), []).append(p["value"])
    of = lambda name: max((statistics.fmean(v) for (pod, container), v in stopped.items()
                           if pod.startswith(name) and container != "istio-proxy"), default=0.0)
    out |= {"throttled_frontend": of("frontend"), "throttled_most": of("")}
    memory = total(within(series(where, "namespace_pod_container:memory_working_set_bytes"), since, until))
    return {k: round(v, 4) for k, v in out.items()} | {"memory_mib": round(memory / 2**20)}


def steps(where, plan, cell):
    """E1: the latency of each step from the summary of k6, exact; its CPU, from Prometheus, of the part of the
    step whose last minute is all within it."""
    began = when(load(where / "calibration.state")["startedAt"]) + seconds(plan["load"]["warmup"])
    each, out = seconds(cell["step"]), {}
    for i, step in enumerate(load(where / "calibration-summary.json")["steps"]):
        rate, start = step["rate"], began + i * each
        found = {"p50_ms": round(step["p50"], 2), "p95_ms": round(step["p95"], 2), "p99_ms": round(step["p99"], 2),
                 "failed": round(step["failed"], 5), **consumption(where, start + SETTLE + 60, start + each, rate)}
        out |= {f"{k}@{rate}": v for k, v in found.items()}
        if rate == plan["load"]["rate"]:
            out |= found
    return out


def with_load(where, plan, cell):
    """A run with the load and the witness: how the shop was before anything happened, and what the fault cost."""
    pages = [{"start": int(r["unix_ms"]) / 1000, "ms": int(r["ms"]), "ok": 200 <= int(r["status"]) < 400}
             for r in rows(where / "witness-requests.csv") if r["phase"] != "warmup"]
    first, at = pages[0]["start"], seconds(plan["load"]["fault_at"])
    summary = load(where / "load-summary.json")["metrics"]
    quiet = slowdown.stretch(pages, first, first + at - 2)
    out = {"quiet_p95_ms": quiet["p95_ms"], "quiet_p50_ms": quiet["p50_ms"], "quiet_failed": quiet["failed"],
           "load_failed": summary["http_req_failed{scenario:load}"]["passes"],
           "load_p50_ms": round(summary["http_req_duration{scenario:load}"]["med"], 2),
           "load_p95_ms": round(summary["http_req_duration{scenario:load}"]["p(95)"], 2)}
    pace = plan["load"]["rate"] + 4 * plan["load"]["witness"]       # pages a second: four a purchase
    out |= {f"quiet_{k}": v for k, v in consumption(where, first + 60, first + at, pace).items()}
    return out | {"ref": nothing, "e2": kill, "e2b": gray, "e3n": neighbor}[cell["experiment"]](where, pages, first, at)


def nothing(where, pages, first, at):
    """No fault: the same two stretches as the neighbor's, 2 min and 2 min. How far from 1 is nothing (ADR 0010)."""
    before, after = slowdown.stretch(pages, first, first + at), slowdown.stretch(pages, first + at, first + 2 * at)
    return {f"times_slower_{k}": worst(slowdown.ratio(after, before, f"{k}_ms"), too_many_failed(before, after, f"{k}_ms"))
            for k in ("p95", "p50")}


def too_many_failed(before, during, key):
    """There was a percentile before, and none while it was on: too many pages failed to give one."""
    return bool(before and before[key] and during and during[key] is None)


def admission(where, since, rule):
    """How long a part of the admission took with the pod that replaced the one killed, in ms; 1 min of its rule, which
    is empty when no pod is created."""
    took = [p["value"] for p in within(series(where, rule), since, since + 75)]
    return rounded(1000 * statistics.median(took), 1) if took else None


def kill(where, pages, first, at):
    cost, fault = load(where / "mttr.json"), load(where / "fault.json")
    since, security = when(fault["start"]), FACTORS[load(where / "run.json")["namespace"].removeprefix("boutique-")][1]
    # The time of the admission of H4b (ADR 0022, 0025): what Kyverno took with the new pod, its two questions. Its webhooks only look at the
    # namespaces with security, so in A and C nobody asks it, and that is a 0; but only if istiod says that there was a
    # new pod to admit, and in B and D only if Kyverno says so: otherwise the number can't be read.
    injection = admission(where, since, "istiod:sidecar_injection_duration_seconds:mean_rate1m")
    kyverno = admission(where, since, "kyverno:pod_admission_duration_seconds:mean_rate1m")
    return {"served_again_s": worst(cost["served_again_s"], True), "pod_ready_s": max(p["ready_s"] for p in cost["new_pods"]),
            "purchases_failed": cost["witness_after"]["failed"], "kyverno_ms": kyverno if security else 0 if injection is not None else None,
            "injection_ms": injection,
            # The whole creation, as the API server saw it: where it is one, as in kind; empty in AKS.
            "admission_ms": admission(where, since, "apiserver:pod_create_duration_seconds:mean_rate1m")}


def gray(where, pages, first, at):
    cost = load(where / "mttr.json")
    ejected = [p["value"] for p in series(where, "namespace_service:outlier_ejections_active:max") if p["service"] == "productcatalogservice"]
    return {"failed_while_on": cost["witness_during"]["share_failed"], "served_again_after_end_s": worst(cost["served_again_after_end_s"], True),
            "purchases_failed": cost["witness_during"]["failed"], "ejected": max(ejected, default=None)}


def neighbor(where, pages, first, at):
    cost, fault = load(where / "slowdown.json"), load(where / "fault.json")
    since, until = when(fault["start"]), when(fault["end"])
    waited = {}
    for p in within(series(where, "namespace_pod_container:cpu_waiting_seconds:rate1m"), since + 60, until):
        if p["pod"] in fault["victims"] and p["container"] == "server":
            waited.setdefault(p["pod"], []).append(p["value"])
    slow = {f"times_slower_{k}": worst(cost[f"times_slower_{k}"], too_many_failed(cost["before"], cost["while_on"], f"{k}_ms"))
            for k in ("p95", "p50")}
    return {**slow, "before_p95_ms": cost["before"]["p95_ms"],
            "while_on_p95_ms": worst(cost["while_on"]["p95_ms"], too_many_failed(cost["before"], cost["while_on"], "p95_ms")),
            "neighbor_cpu": fault["used_cpu"],
            "services_on_its_node": len(fault["shop_on_its_node"]),
            "frontend_waited": rounded(max((statistics.fmean(v) for v in waited.values()), default=None), 4)}


def intruder(where, plan, cell):
    tries = {name: s for name, s in load(where / "fault.json")["summary"].items() if name.startswith("intruder")}
    got_in, asked = sum(s["in"] for s in tries.values()), sum(s["attempts"] for s in tries.values())
    return {"got_in": round(got_in / asked, 4), "attempts": asked,
            "stopped_by_network_policy": int(any("NetworkPolicy" in s["stopped_by"] for s in tries.values()))}


# The index

def line(verdict):
    if not verdict["valid"]:
        return f"{verdict['status'].upper()}: {'; '.join(verdict['problems'])}"
    if verdict["unread"]:
        return f"valid, but {verdict['unread']}"
    return f"valid, {verdict['number']} {NUMBERS[verdict['cell']['experiment']][1]}"


def found(out, plan, cell):
    """The directories of a run, one per attempt, the first one first."""
    name = re.compile(re.escape(f"{plan['name']}-{cell['id']}-") + r"(\d+)")
    return sorted((d for d in out.glob("*") if d.is_dir() and name.fullmatch(d.name)), key=lambda d: int(d.name.rsplit("-", 1)[1]))


def write_index(out, plan, cells):
    """index.csv and measures.csv, from what there is; the rows of the index."""
    verdicts = {cell["id"]: [judge(d, plan, cell) for d in found(out, plan, cell)] for cell in cells}
    every = [v for tried in verdicts.values() for v in tried]
    # Two runs at once were measured with each other's load: neither of them counts. Not files put in the directory
    # of another run, whose times are those of the run they came from.
    own = lambda v: load(out / v["run"] / "run.json").get("run") == v["run"]
    timed = sorted((v for v in every if v["start"] and v["end"] and own(v)), key=lambda v: v["start"])
    for a, b in zip(timed, timed[1:]):
        if b["start"] < a["end"]:
            for v, other in ((a, b), (b, a)):
                v.update(valid=False, status="not valid", problems=[*v["problems"], f"at the same time as {other['run']}"])

    index, numbers = [], []
    for cell in cells:
        base = {k: cell[k] for k in ("position", "experiment", "scenario", "session", "round")} | {"run": cell["id"]}
        tried = verdicts[cell["id"]]
        for v in tried:
            index.append({**base, "attempt": v["attempt"], "status": v["status"], "start": v["start"], "minutes": minutes(v),
                          "commit": (v["commit"] or "")[:8], "number": v["number"], "unit": NUMBERS[cell["experiment"]][1],
                          "why": "; ".join(v["problems"]) or v["unread"], "directory": v["run"]})
        counts = next((v for v in tried if v["valid"]), None)
        if not counts:
            index.append({**base, "status": "missing", "why": f"tried {len(tried)} times" if tried else "never made"})
            continue
        factors = dict(zip(("mesh", "security", "resilience"), FACTORS[cell["scenario"]]))
        for name, value in counts["measures"].items():
            name, _, step = name.partition("@")
            numbers.append({**base, **factors, "measure": name, "step": step, "value": value})
    known = {v["run"] for v in every} | {"tables"}
    index += [{"run": d.name, "status": "not in the plan", "directory": d.name, "why": "a directory that is none of the plan's"}
              for d in sorted(out.glob("*")) if d.is_dir() and d.name not in known]
    out.mkdir(parents=True, exist_ok=True)
    write(out / "index.csv", INDEX, index)
    write(out / "measures.csv", MEASURES, numbers)
    return index


def minutes(verdict):
    if not (verdict["start"] and verdict["end"]):
        return ""
    return round((when(verdict["end"]) - when(verdict["start"])) / 60, 1)


def write(path, fields, lines):
    with path.open("w", newline="") as f:
        out = csv.DictWriter(f, fields, restval="", extrasaction="ignore")
        out.writeheader()
        out.writerows(lines)


def print_index(index, out):
    """The index, to be read; 1 if something is missing or there is something that shouldn't."""
    for r in index:
        shown = r.get("why") or f"{r['number']} {r['unit']}"
        print(f"{r.get('position', ''):>3}  {r['run']:18} {r.get('attempt') or '':>1}  {r['status']:15} {(r.get('start') or '')[:19]:19}  "
              f"{r.get('commit', ''):8}  {shown}")
    count = lambda status: sum(r["status"] == status for r in index)
    planned = len({r["position"] for r in index if r.get("position")})
    commits = sorted({r["commit"] for r in index if r["status"] == "valid"})
    print(f"\n{planned} runs in the plan: {planned - count('missing')} done, {count('missing')} missing. {count('not valid')} attempts "
          f"weren't valid, {count('cut')} were cut, and {count('not in the plan')} directories aren't of the plan.")
    print(f"Measured: {', '.join(commits) or 'nothing'}" + (", MORE THAN ONE COMMIT" if len(commits) > 1 else "")
          + f". In {out}/index.csv and measures.csv")
    unread = sum(r["status"] == "valid" and bool(r["why"]) for r in index)
    if unread:
        print(f"{unread} runs count and their number can't be read: results.py has to be put right, not the runs")
    return 1 if unread or count("missing") or count("not in the plan") or len(commits) > 1 else 0
