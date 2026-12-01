#!/usr/bin/env python3
"""The two recovery times (MTTR) of a fault: until the pod is ready, and until the user is served.

The first is Kubernetes': the seconds from the fault until the pod that replaces the one killed is
ready, from the pod's own timestamps in kube-state-metrics (ADR 0002). The second is the user's:
the seconds from the fault until the witness (witness.js) is served again as it was before the
fault. They differ: a pod can be ready and the user still get errors (a client that waits before
connecting again, fault 4), or the user never notice (a second replica took over).

The second, precisely (ADR 0005). From the page loads of the witness (<run>/witness-requests.csv),
each with the time it was asked for and whether it worked (2xx or 3xx):

- The baseline is the witness before the fault: over the 60 s before it (BASELINE), the worst
  window of 10 s (WINDOW), as the share of its page loads that worked. Only the page loads that had
  ended before the fault: one in flight when the pod was killed belongs to the fault. Before a
  fault the witness usually gets every page, and the baseline is 100 %; if it didn't, this is how
  much worse a window could be without any fault.
- The user is served again at the first moment t after the fault from which every window of 10 s
  that starts in the next 30 s (HOLD) is at least as good as the baseline: back, and staying back.
  t is the fault itself, or the moment a page load was asked for.
- MTTR = t - fault. 0 if the witness never got worse.

    python3 k6/mttr.py results/<run> --fault 2026-12-01T18:46:10.612Z [--prometheus http://localhost:9090]

With --prometheus, the first MTTR too: each pod of the scenario created after the fault (minus 2 s,
the precision of the pod's timestamps), and the seconds from the fault until it was ready.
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


def user_mttr(loads, ends, fault):
    before = Loads((t, ok) for (t, ok), end in zip(loads, ends) if fault - BASELINE <= t and end <= fault)
    if not before.times:
        sys.exit("no page loads of the witness ended in the minute before the fault")
    shares = [before.share(t, t + WINDOW) for t in before.times if t + WINDOW <= fault]
    baseline = min(s for s in shares if s is not None)

    every = Loads(loads)
    good = functools.lru_cache(maxsize=None)(
        lambda t: (s := every.share(t, t + WINDOW)) is not None and s >= baseline)
    candidates = [fault] + [t for t in every.times if t > fault]
    for i, t in enumerate(candidates):
        if t + HOLD + WINDOW > every.times[-1]:
            break
        if all(good(c) for c in itertools.takewhile(lambda c: c <= t + HOLD, candidates[i:])):
            return baseline, t - fault
    return baseline, None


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


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("run", help="the directory of the run (results/<run>)")
    parser.add_argument("--fault", required=True, help="when the fault started, ISO 8601 UTC with Z")
    parser.add_argument("--prometheus", help="to read the first MTTR too (http://localhost:9090)")
    args = parser.parse_args()

    run = pathlib.Path(args.run)
    fault = when(args.fault)
    with (run / "witness-requests.csv").open() as f:
        rows = list(csv.DictReader(f))
    loads = [(int(r["unix_ms"]) / 1000, worked(r["status"])) for r in rows]
    ends = [(int(r["unix_ms"]) + int(r["ms"])) / 1000 for r in rows]

    after = [(t, ok) for t, ok in loads if t >= fault]
    failed = [t for t, ok in after if not ok]
    print(f"witness: {len(after)} page loads after the fault, {len(failed)} failed", end="")
    if failed:
        print(f", from {min(failed) - fault:+.1f} s to {max(failed) - fault:+.1f} s")
    else:
        print()
    baseline, mttr = user_mttr(loads, ends, fault)
    print(f"  baseline: {100 * baseline:.1f} % of page loads worked in the worst 10 s of the minute before")
    if mttr is None:
        print("  user served again: not within the run (or too close to its end to hold for 30 s)")
    else:
        print(f"  user served again: {mttr:.1f} s after the fault")
    if args.prometheus:
        info = json.loads((run / "run.json").read_text())
        pod_mttr(args.prometheus, info["namespace"], fault, when(info["end"]))


if __name__ == "__main__":
    main()
