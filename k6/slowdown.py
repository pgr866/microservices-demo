#!/usr/bin/env python3
"""What a noisy neighbor cost the user: how many times slower the slowest pages were while it was on (H3).

The neighbor (isolation/e3-neighbor.yaml) kills no pod and breaks no call: it takes CPU from the pods of its
node, and what the user may notice is that the shop is slower. How slow it was already doesn't count, so each
run is compared with itself (ADR 0010):

- Before: the witness (witness.js) over the 2 min before the neighbor started, as long as it was on, all of it
  after the warm-up. The same pods, on the same nodes, at the same rate.
- While it was on: from its first moment to its last, as it says in its own log (<run>/fault.json).
- After: from 5 s after it ended. It isn't compared with the others: it says whether the shop went back to what
  it was. If it didn't, what made it slow wasn't the neighbor.

Of each, the p95 of the page loads of the witness (<run>/witness-requests.csv): the time under which 95 of every
100 were served, the slowest pages. A page that failed counts as one that never came, slower than any other:
an error that comes back at once would otherwise make the shop look faster. With more than 5 % failed, there is
no p95 to give.

The number of H3 is p95 while it was on, divided by p95 before: 1 is a neighbor that nobody noticed. One that
isn't there gives 1 too, or close to it: --start and --end measure the same two stretches of a run without any.

    python3 k6/slowdown.py results/<run>
    python3 k6/slowdown.py results/<run> --start 2026-12-03T15:10:00Z --end 2026-12-03T15:12:00Z

It prints it and writes it to <run>/slowdown.json. Only the standard library of Python.
"""
import argparse
import csv
import datetime
import json
import math
import pathlib
import sys

SETTLE = 5.0        # s after the end in which the pages that were waiting are still being served
SHORTEST = 30.0     # s of witness that each stretch needs: ~240 pages, 12 of them over the p95


def when(text):
    return datetime.datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()


def percentile(values, q):
    """The smallest value with at least a share q of them at or under it (nearest rank)."""
    return sorted(values)[max(0, math.ceil(q * len(values)) - 1)]


def stretch(rows, since, until):
    """The page loads of the witness asked for in [since, until), and served or failed by then or later."""
    pages = [r for r in rows if since <= r["start"] < until]
    if until - since < SHORTEST or not pages:
        return None
    times = [r["ms"] if r["ok"] else math.inf for r in pages]
    p50, p95 = percentile(times, 0.5), percentile(times, 0.95)
    return {"seconds": round(until - since, 1), "pages": len(pages), "failed": sum(not r["ok"] for r in pages),
            "p50_ms": None if p50 == math.inf else p50, "p95_ms": None if p95 == math.inf else p95}


def ratio(a, b, key):
    return round(a[key] / b[key], 2) if a and b and a[key] and b[key] else None


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("run", help="the directory of the run (results/<run>)")
    parser.add_argument("--start", help="when the neighbor started, ISO 8601 UTC with Z; by default, that of fault.json")
    parser.add_argument("--end", help="when it ended; by default, that of fault.json")
    args = parser.parse_args()

    run = pathlib.Path(args.run)
    info = {"start": args.start, "end": args.end, "problems": []}
    if not args.start:
        info = json.loads((run / "fault.json").read_text())
        for problem in info["problems"]:
            print(f"NOT VALID: {problem}")
    if not info.get("start") or not info.get("end"):
        sys.exit("no neighbor to measure, or no end of it")
    start, end = when(info["start"]), when(info["end"])

    with (run / "witness-requests.csv").open() as f:
        rows = [{"start": int(r["unix_ms"]) / 1000, "ms": int(r["ms"]), "ok": 200 <= int(r["status"]) < 400,
                 "phase": r["phase"]} for r in csv.DictReader(f)]
    measured = [r for r in rows if r["phase"] != "warmup"]
    if not measured:
        sys.exit("no page loads of the witness after the warm-up")
    first, last = measured[0]["start"], measured[-1]["start"]
    parts = {"before": stretch(measured, max(first, start - (end - start)), start),
             "while_on": stretch(measured, start, end),
             "after": stretch(measured, end + SETTLE, last)}
    out = {"start": info["start"], "end": info["end"], "valid": not info["problems"], "start_at_s": round(start - first, 1),
           **parts, "times_slower_p95": ratio(parts["while_on"], parts["before"], "p95_ms"),
           "times_slower_p50": ratio(parts["while_on"], parts["before"], "p50_ms")}

    print(f"neighbor: on for {end - start:.1f} s, from {out['start_at_s']} s into the measurement")
    for name, p in parts.items():
        if p:
            ms = {k: f"{p[k]} ms" if p[k] is not None else "none, too many failed" for k in ("p50_ms", "p95_ms")}
            print(f"  witness {name.replace('_', ' '):8}  p95 {ms['p95_ms']}, median {ms['p50_ms']}; "
                  f"{p['failed']} of {p['pages']} pages failed, in {p['seconds']:.0f} s")
        else:
            print(f"  witness {name.replace('_', ' '):8}  too short to measure")
    if out["times_slower_p95"] is None:
        print("  no number for H3: one of the two stretches has no p95")
    else:
        print(f"  the slowest pages took {out['times_slower_p95']} times as long as before it, the median {out['times_slower_p50']}")
    (run / "slowdown.json").write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main()
