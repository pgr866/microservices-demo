#!/usr/bin/env python3
"""Export the queries of the campaign from Prometheus to CSV, before the cluster is destroyed.

Each recording rule of rules.yaml (the queries of each hypothesis) is read over a time range with
the query_range API of Prometheus, at the pace of the scrapes (15 s), and written to a CSV file of
its own: one row per series and time, with a column per label. Rules, not raw metrics: they keep
what each experiment measured after its namespace is gone, and they are what the dashboards show.
A manifest.json records the range, the queries, and how many rows and series each one gave: a
query with 0 series is listed, since an empty result is not an error for Prometheus (fault 33).

Run it with Prometheus reachable, from the root of the repo:

    kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090 &
    python3 observability/export.py --since 2h --out results/<session>
    python3 observability/export.py --start 2026-12-01T13:00:00Z --end 2026-12-01T15:00:00Z --out <dir>

--namespace keeps only the series of one scenario (those with that label; the API server's and
Cilium's have none and are kept). --query adds an expression of its own, as name=expr. Only the
standard library of Python: it runs on any runner of the experiment pipeline (Task 12).
"""
import argparse
import csv
import datetime
import json
import pathlib
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

RULES = pathlib.Path(__file__).resolve().parent / "rules.yaml"
# Prometheus refuses a query_range of more than 11,000 points per series: at 15 s, 45 h. The range
# is read in pieces of 12 h.
CHUNK = 12 * 3600


def records():
    """The names of the recording rules of rules.yaml, in order (no YAML parser needed)."""
    return re.findall(r"^\s*- record:\s*(\S+)\s*$", RULES.read_text(), flags=re.MULTILINE)


def when(text):
    return datetime.datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()


def duration(text):
    units = {"s": 1, "m": 60, "h": 3600, "d": 86400}
    match = re.fullmatch(r"(\d+)([smhd])", text)
    if not match:
        sys.exit(f"--since takes a number and a unit (90s, 30m, 2h, 1d), not {text}")
    return int(match.group(1)) * units[match.group(2)]


def query_range(url, expr, start, end, step):
    """Every series of expr over [start, end], as {labels: [(time, value), ...]}."""
    series = {}
    t = start
    while t <= end:
        stop = min(t + CHUNK, end)
        params = urllib.parse.urlencode({"query": expr, "start": t, "end": stop, "step": step})
        try:
            with urllib.request.urlopen(f"{url}/api/v1/query_range?{params}", timeout=120) as r:
                body = json.load(r)
        except urllib.error.HTTPError as e:
            sys.exit(f"{expr}: {e.code} {e.read().decode()[:300]}")
        except urllib.error.URLError as e:
            sys.exit(f"Prometheus not reachable at {url}: {e.reason} (is the port-forward up?)")
        for s in body["data"]["result"]:
            key = tuple(sorted((k, v) for k, v in s["metric"].items() if k != "__name__"))
            series.setdefault(key, []).extend((float(ts), v) for ts, v in s["values"])
        t = stop + step
    return series


def write(path, series):
    labels = sorted({k for key in series for k, _ in key})
    rows = 0
    with path.open("w", newline="") as f:
        out = csv.writer(f)
        out.writerow(["time", "unix"] + labels + ["value"])
        for key in sorted(series):
            values = dict(key)
            for ts, value in sorted(series[key]):
                iso = datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).isoformat()
                out.writerow([iso.replace("+00:00", "Z"), f"{ts:.3f}"]
                             + [values.get(k, "") for k in labels] + [value])
                rows += 1
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--prometheus", default="http://localhost:9090")
    parser.add_argument("--since", help="the last 90s, 30m, 2h, 1d...")
    parser.add_argument("--start", help="ISO 8601 time, UTC with Z")
    parser.add_argument("--end", help="ISO 8601 time, UTC with Z (default: now)")
    parser.add_argument("--step", type=float, default=15, help="seconds between points (15)")
    parser.add_argument("--namespace", help="only the series of this scenario")
    parser.add_argument("--query", action="append", default=[], metavar="NAME=EXPR")
    parser.add_argument("--out", required=True, help="directory for the CSV files")
    args = parser.parse_args()

    end = when(args.end) if args.end else datetime.datetime.now(datetime.timezone.utc).timestamp()
    if args.since:
        start = end - duration(args.since)
    elif args.start:
        start = when(args.start)
    else:
        sys.exit("--since or --start")

    queries = {name: name for name in records()}
    for q in args.query:
        name, _, expr = q.partition("=")
        queries[name] = expr
    if args.namespace:
        queries = {name: f'{expr}{{namespace="{args.namespace}"}} or ({expr} unless {expr}{{namespace!=""}})'
                   if name in records() else expr for name, expr in queries.items()}

    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    manifest = {"prometheus": args.prometheus, "start": start, "end": end, "step": args.step,
                "namespace": args.namespace, "queries": {}}
    for name, expr in queries.items():
        series = query_range(args.prometheus, expr, start, end, args.step)
        rows = write(out / f"{name.replace(':', '__')}.csv", series)
        manifest["queries"][name] = {"expr": expr, "series": len(series), "rows": rows}
        print(f"{len(series):4d} series {rows:7d} rows  {name}" + ("   (EMPTY)" if not series else ""))
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"\n{out}/: {len(queries)} CSV files and manifest.json")


if __name__ == "__main__":
    main()
