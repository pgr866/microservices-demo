#!/usr/bin/env python3
"""What the fault of a run cost: the recovery times (MTTR) of a pod-kill, or the failures of a gray one.

When the fault started, and ended if it has a duration, is in <run>/fault.json, as Chaos Mesh wrote it
down (chaos/inject.py); --fault and --end give them by hand, for a fault provoked by hand.

A fault with no duration, a pod-kill (E2), is over as it happens, and what counts is the recovery, twice
from the same origin, the fault:

- The first is Kubernetes': the seconds until the pod that replaces the one killed is ready, from the
  pod's own timestamps (ADR 0002), in whole seconds.
- The second is the user's: the seconds until the witness (witness.js) is served again as it was before
  the fault. They differ: a pod can be ready and the user still get errors (a client that waits before
  connecting again, fault 4), or the user never notice (a second replica took over).

A fault with a duration, the gray failure (E2b), creates no pod, so it has no first recovery time, and
it lasts what we say: what counts is what it broke meanwhile (ADR 0007):

- The purchases of the witness that failed while it was on, as a share of those it started. Purchases
  and not page loads: it starts two a second whatever happens, and stops each at its first page that
  fails, so the worse the shop goes, the fewer pages it asks for.
- What it left behind: the seconds from its end until the witness is served again as before.

"Served again as before", precisely (ADR 0005). From the page loads of the witness
(<run>/witness-requests.csv), each with the time it was asked for and whether it worked (2xx or 3xx):

- The baseline is the witness before the fault: over the 60 s before it (BASELINE), the worst
  window of 10 s (WINDOW), as the share of its page loads that worked. Only the page loads that had
  ended before the fault: one in flight when it started belongs to the fault. Before a fault the
  witness usually gets every page, and the baseline is 100 %; if it didn't, this is how much worse a
  window could be without any fault.
- The user is served again at the first moment t, from the origin (the fault, or its end) on, from
  which every window of 10 s that starts in the next 30 s (HOLD) is at least as good as the baseline:
  back, and staying back. t is the origin itself, or the moment a page load was asked for.
- The recovery time is t - origin. 0 if the witness wasn't worse from the origin on.

    python3 k6/mttr.py results/<run>
    python3 k6/mttr.py results/<run> --fault 2026-12-01T18:46:10.612Z [--end ...] [--prometheus http://localhost:9090]

It prints them and writes them to <run>/mttr.json. With --prometheus, the first recovery time from
kube-state-metrics too, which is what a fault by hand has instead of fault.json: each pod of the scenario
created after the fault (minus 2 s, the precision of the pod's timestamps).
"""
import argparse
import bisect
import csv
import datetime
import functools
import itertools
import json
import pathlib
import sys
import urllib.parse
import urllib.request

BASELINE, WINDOW, HOLD = 60.0, 10.0, 30.0


def when(text):
    return datetime.datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()


def worked(status):
    return 200 <= int(status) < 400


class Loads:
    """The page loads of the witness, by the time each was asked for, with whether it worked."""

    def __init__(self, loads):
        loads = sorted(loads)
        self.times = [t for t, _ in loads]
        self.worked = [0]
        for _, ok in loads:
            self.worked.append(self.worked[-1] + ok)

    def share(self, start, end):
        """The share of the page loads asked for in [start, end) that worked; None if none were."""
        i, j = bisect.bisect_left(self.times, start), bisect.bisect_left(self.times, end)
        return (self.worked[j] - self.worked[i]) / (j - i) if j > i else None


def user_mttr(loads, ends, fault, origin):
    """The baseline, and the seconds from the origin until the witness is served again as before."""
    before = Loads((t, ok) for (t, ok), end in zip(loads, ends) if fault - BASELINE <= t and end <= fault)
    if not before.times:
        sys.exit("no page loads of the witness ended in the minute before the fault")
    shares = [before.share(t, t + WINDOW) for t in before.times if t + WINDOW <= fault]
    baseline = min(s for s in shares if s is not None)

    every = Loads(loads)
    good = functools.lru_cache(maxsize=None)(
        lambda t: (s := every.share(t, t + WINDOW)) is not None and s >= baseline)
    candidates = [origin] + [t for t in every.times if t > origin]
    for i, t in enumerate(candidates):
        if t + HOLD + WINDOW > every.times[-1]:
            break
        if all(good(c) for c in itertools.takewhile(lambda c: c <= t + HOLD, candidates[i:])):
            return baseline, t - origin
    return baseline, None


def failures(rows, since, until):
    """The page loads of the witness that the fault may have touched, in flight when it started too."""
    touched = [r for r in rows if r["end"] >= since and r["start"] < until]
    failed = [r for r in touched if not r["ok"]]
    # A purchase starts at the home page and stops at its first page that fails: as many failed
    # purchases as failed pages.
    purchases = sum(r["step"] == "home" for r in touched)
    return {"purchases": purchases, "pages": len(touched), "failed": len(failed),
            "share_failed": round(len(failed) / purchases, 4) if purchases else None,
            "first_s": round(min(r["start"] for r in failed) - since, 1) if failed else None,
            "last_s": round(max(r["start"] for r in failed) - since, 1) if failed else None}


def prometheus(url, expr, at):
    q = urllib.parse.urlencode({"query": expr, "time": at})
    with urllib.request.urlopen(f"{url}/api/v1/query?{q}", timeout=30) as r:
        return json.load(r)["data"]["result"]


def pod_mttr(url, namespace, fault, at):
    created = prometheus(url, f'kube_pod_created{{namespace="{namespace}"}}', at)
    ready = {r["metric"]["pod"]: float(r["value"][1])
             for r in prometheus(url, f'kube_pod_status_ready_time{{namespace="{namespace}"}}', at)}
    for r in sorted(created, key=lambda r: r["metric"]["pod"]):
        pod, t = r["metric"]["pod"], float(r["value"][1])
        if t >= fault - 2:
            seconds = f"{ready[pod] - fault:.0f} s" if pod in ready else "not ready"
            print(f"  pod ready: {pod}, created {t - fault:+.0f} s, ready {seconds} after the fault")


def served(seconds, origin):
    if seconds is None:
        return "not within the run (or too close to its end to hold for 30 s)"
    return f"{seconds:.1f} s after {origin}"


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("run", help="the directory of the run (results/<run>)")
    parser.add_argument("--fault", help="when the fault started, ISO 8601 UTC with Z; by default, that of fault.json")
    parser.add_argument("--end", help="when it ended, if it had a duration; by default, that of fault.json")
    parser.add_argument("--prometheus", help="to read the first MTTR there too (http://localhost:9090)")
    args = parser.parse_args()

    run = pathlib.Path(args.run)
    info = {"start": args.fault, "end": args.end}
    if not args.fault:
        info = json.loads((run / "fault.json").read_text())
        for problem in info["problems"]:
            print(f"NOT VALID: {problem}")
        if "start" not in info:
            sys.exit("no fault to measure")
        if info.get("duration") and "end" not in info:
            sys.exit("the fault has no end to measure")
    fault, end = when(info["start"]), when(info["end"]) if info.get("end") else None

    with (run / "witness-requests.csv").open() as f:
        rows = [{"start": int(r["unix_ms"]) / 1000, "end": (int(r["unix_ms"]) + int(r["ms"])) / 1000,
                 "ok": worked(r["status"]), "step": r["step"], "phase": r["phase"]} for r in csv.DictReader(f)]
    loads, ends = [(r["start"], r["ok"]) for r in rows], [r["end"] for r in rows]
    measured = [r["start"] for r in rows if r["phase"] != "warmup"]
    out = {"fault": info["start"], "end": info.get("end"), "valid": not info.get("problems"),
           "fault_at_s": round(fault - min(measured), 1) if measured else None}
    print(f"fault: {info['start']}, {out['fault_at_s']} s into the measurement", end="")
    print(f", for {end - fault:.1f} s" if end else "")

    baseline, seconds = user_mttr(loads, ends, fault, end or fault)
    seconds = None if seconds is None else round(seconds, 1)
    out["baseline"] = round(baseline, 4)
    during = failures(rows, fault, end or float("inf"))
    out["witness_during" if end else "witness_after"] = during
    print(f"witness: {during['failed']} of {during['purchases']} purchases failed "
          f"({100 * (during['share_failed'] or 0):.1f} %) {'while it was on' if end else 'from the fault on'}", end="")
    print(f", from {during['first_s']:+.1f} s to {during['last_s']:+.1f} s" if during["failed"] else "")
    print(f"  baseline: {100 * baseline:.1f} % of page loads worked in the worst 10 s of the minute before")
    if end:
        after = failures([r for r in rows if r["start"] >= end], end, float("inf"))
        out["witness_after"], out["served_again_after_end_s"] = after, seconds
        print(f"  {after['failed']} more failed after it ended; served as before {served(seconds, 'its end')}")
    else:
        for pod in info.get("new_pods", []):
            pod["ready_s"] = round(when(pod["ready"]) - fault)
            print(f"  pod ready: {pod['ready_s']} s after the fault ({pod['pod']})")
        out["new_pods"], out["served_again_s"] = info.get("new_pods", []), seconds
        print(f"  user served again: {served(seconds, 'the fault')}")
    if (run / "load-summary.json").exists():
        load = json.loads((run / "load-summary.json").read_text())["metrics"]["http_req_failed{scenario:load}"]
        out["load"] = {"failed": load["passes"], "requests": load["passes"] + load["fails"]}
        print(f"load: {load['passes']} of {load['passes'] + load['fails']} requests failed in the whole measurement")
    if args.prometheus:
        described = json.loads((run / "run.json").read_text())
        pod_mttr(args.prometheus, described["namespace"], fault, when(described["end"]))
    (run / "mttr.json").write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main()
