#!/usr/bin/env python3
"""What the noisy neighbor cost: how many times slower the slowest pages of the witness were while it was on (H3).

    python3 k6/slowdown.py results/<run>

Each run is compared with itself (ADR 0010): the p95 of the witness while the neighbor was on, divided by that of
the same time before it. 1 is a neighbor that nobody noticed. The p95 after it only says whether the shop went back
to what it was: if it didn't, what made it slow wasn't the neighbor.

A page that failed counts as one that never came, the slowest of all: an error that comes back at once would make
the shop look faster. With more than 5 % failed there is no p95.

It prints it and writes it to <run>/slowdown.json. campaign/results.py uses its functions too.
"""
import csv
import datetime
import json
import math
import pathlib
import sys

SETTLE = 5.0        # s after its end that are left out: the pages that were waiting are still being served
SHORTEST = 30.0     # s of witness that a stretch needs: ~240 pages, 12 of them over the p95


def when(text):
    return datetime.datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()


def percentile(values, q):
    """The smallest value with at least a share q of them at or under it."""
    return sorted(values)[max(0, math.ceil(q * len(values)) - 1)]


def stretch(rows, since, until):
    """The pages of the witness asked for between two moments; None if it is too short."""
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
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    run = pathlib.Path(sys.argv[1])
    info = json.loads((run / "fault.json").read_text())
    for problem in info["problems"]:
        print(f"NOT VALID: {problem}")
    if not info.get("start") or not info.get("end"):
        sys.exit("no neighbor to measure, or no end of it")
    start, end = when(info["start"]), when(info["end"])

    with (run / "witness-requests.csv").open() as f:
        rows = [{"start": int(r["unix_ms"]) / 1000, "ms": int(r["ms"]), "ok": 200 <= int(r["status"]) < 400}
                for r in csv.DictReader(f) if r["phase"] != "warmup"]
    if not rows:
        sys.exit("no page loads of the witness after the warm-up")
    first, last = rows[0]["start"], rows[-1]["start"]
    parts = {"before": stretch(rows, max(first, start - (end - start)), start),
             "while_on": stretch(rows, start, end),
             "after": stretch(rows, end + SETTLE, last)}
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
