#!/usr/bin/env python3
"""What the fault of a run cost, from the pages of the witness and from fault.json (chaos/inject.py).

    python3 k6/mttr.py results/<run>

A pod-kill (E2) has two recovery times, both from the moment of the fault:
- that of Kubernetes: until the pod that takes the place of the dead one is ready (ADR 0002);
- that of the user: until the witness is served again as before (ADR 0005).

A gray failure (E2b) lasts what we say and creates no pod, so what counts is (ADR 0007):
- the purchases of the witness that failed while it was on;
- the seconds from its end until the witness is served again as before.

"Served again as before": the share of the pages of the witness that worked, in windows of 10 s. The worst
window of the minute before the fault is the baseline, and the witness is served again at the first moment
from which every window that starts in the next 30 s is at least as good.

It prints it and writes it to <run>/mttr.json.
"""
import csv
import datetime
import json
import pathlib
import sys

BASELINE, WINDOW, HOLD = 60.0, 10.0, 30.0


def when(text):
    return datetime.datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()


def share(pages, start):
    """The share of the pages asked for in the window that starts then that worked; None if there were none."""
    ok = [p["ok"] for p in pages if start <= p["start"] < start + WINDOW]
    return sum(ok) / len(ok) if ok else None


def served_again(pages, fault, origin):
    """The baseline, and the seconds from the origin (the fault, or its end) until the witness is served as before."""
    # A page that was on its way when the fault started belongs to the fault.
    before = [p for p in pages if fault - BASELINE <= p["start"] and p["end"] <= fault]
    if not before:
        sys.exit("no page loads of the witness ended in the minute before the fault")
    baseline = min(share(before, p["start"]) for p in before if p["start"] + WINDOW <= fault)

    moments = [origin] + [p["start"] for p in pages if p["start"] > origin]
    good = {t: (got := share(pages, t)) is not None and got >= baseline for t in moments}
    for t in moments:
        if t + HOLD + WINDOW > pages[-1]["start"]:
            break
        if all(good[later] for later in moments if t <= later <= t + HOLD):
            return baseline, round(t - origin, 1)
    return baseline, None


def failures(pages, since, until):
    """The pages of the witness that the fault may have touched, those on their way when it started too."""
    touched = [p for p in pages if p["end"] >= since and p["start"] < until]
    failed = [p for p in touched if not p["ok"]]
    # A purchase starts at the home page and stops at its first page that fails: a failed page, a failed purchase.
    purchases = sum(p["step"] == "home" for p in touched)
    return {"purchases": purchases, "pages": len(touched), "failed": len(failed),
            "share_failed": round(len(failed) / purchases, 4) if purchases else None,
            "first_s": round(failed[0]["start"] - since, 1) if failed else None,
            "last_s": round(failed[-1]["start"] - since, 1) if failed else None}


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    run = pathlib.Path(sys.argv[1])
    info = json.loads((run / "fault.json").read_text())
    for problem in info["problems"]:
        print(f"NOT VALID: {problem}")
    if "start" not in info:
        sys.exit("no fault to measure")
    if info.get("duration") and "end" not in info:
        sys.exit("the fault has no end to measure")
    fault, end = when(info["start"]), when(info["end"]) if info.get("end") else None

    with (run / "witness-requests.csv").open() as f:
        pages = [{"start": int(r["unix_ms"]) / 1000, "end": (int(r["unix_ms"]) + int(r["ms"])) / 1000,
                  "ok": 200 <= int(r["status"]) < 400, "step": r["step"], "phase": r["phase"]} for r in csv.DictReader(f)]
    pages.sort(key=lambda p: p["start"])
    measured = [p["start"] for p in pages if p["phase"] != "warmup"]
    baseline, seconds = served_again(pages, fault, end or fault)
    during = failures(pages, fault, end or float("inf"))
    served = "not within the run (or too close to its end to hold for 30 s)" if seconds is None else f"{seconds:.1f} s after"
    out = {"fault": info["start"], "end": info.get("end"), "valid": not info["problems"],
           "fault_at_s": round(fault - measured[0], 1) if measured else None, "baseline": round(baseline, 4)}

    print(f"fault: {info['start']}, {out['fault_at_s']} s into the measurement" + (f", for {end - fault:.1f} s" if end else ""))
    print(f"witness: {during['failed']} of {during['purchases']} purchases failed ({100 * (during['share_failed'] or 0):.1f} %)"
          + (f", from {during['first_s']:+.1f} s to {during['last_s']:+.1f} s" if during["failed"] else ""))
    print(f"  baseline: {100 * baseline:.1f} % of page loads worked in the worst 10 s of the minute before")
    if end:
        after = failures([p for p in pages if p["start"] >= end], end, float("inf"))
        out |= {"witness_during": during, "witness_after": after, "served_again_after_end_s": seconds}
        print(f"  {after['failed']} more failed after its end; user served again: {served}")
    else:
        pods = [pod | {"ready_s": round(when(pod["ready"]) - fault)} for pod in info.get("new_pods", [])]
        out |= {"witness_after": during, "new_pods": pods, "served_again_s": seconds}
        for pod in pods:
            print(f"  pod ready: {pod['ready_s']} s after ({pod['pod']})")
        print(f"  user served again: {served}")
    (run / "mttr.json").write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main()
