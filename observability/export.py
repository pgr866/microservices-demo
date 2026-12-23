#!/usr/bin/env python3
"""Take what the rules measured (rules.yaml) out of Prometheus, to CSV, before the cluster is destroyed.

    kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090 &
    python3 observability/export.py --since 2h --out results/<session>
    python3 observability/export.py --start 2026-12-01T13:00:00Z --end 2026-12-01T15:00:00Z --out <dir>

One file for each rule, with a value every 15 s, and a manifest.json that says how many series each one gave: one
with 0 isn't an error for Prometheus (fault 33). campaign/campaign.py runs it after each run of the campaign.

--namespace leaves out the other scenarios, but not what has no scenario (Kyverno, istiod, Cilium). --query adds a
query of its own, as name=query.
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
STEP = 15       # s between values, as Prometheus reads and works out


def records():
    """The names of the rules, in their order."""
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
    """The series of a query between two moments, as {labels: [(time, value), ...]}."""
    params = urllib.parse.urlencode({"query": expr, "start": start, "end": end, "step": step})
    try:
        with urllib.request.urlopen(f"{url}/api/v1/query_range?{params}", timeout=120) as r:
            body = json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"{expr}: {e.code} {e.read().decode()[:300]}")
    except urllib.error.URLError as e:
        sys.exit(f"Prometheus not reachable at {url}: {e.reason} (is the port-forward up?)")
    return {tuple(sorted((k, v) for k, v in s["metric"].items() if k != "__name__")): [(float(at), v) for at, v in s["values"]]
            for s in body["data"]["result"]}


def write(path, series):
    """A row for each series and moment, with a column for each label. How many rows."""
    labels = sorted({k for key in series for k, _ in key})
    rows = 0
    with path.open("w", newline="") as f:
        out = csv.writer(f)
        out.writerow(["time", "unix"] + labels + ["value"])
        for key in sorted(series):
            values = dict(key)
            for at, value in series[key]:
                iso = datetime.datetime.fromtimestamp(at, datetime.timezone.utc).isoformat()
                out.writerow([iso.replace("+00:00", "Z"), f"{at:.3f}"] + [values.get(k, "") for k in labels] + [value])
                rows += 1
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--prometheus", default="http://localhost:9090")
    parser.add_argument("--since", help="the last 90s, 30m, 2h, 1d...")
    parser.add_argument("--start", help="ISO 8601 time, UTC with Z")
    parser.add_argument("--end", help="ISO 8601 time, UTC with Z (default: now)")
    parser.add_argument("--namespace", help="only the series of this scenario")
    parser.add_argument("--query", action="append", default=[], metavar="NAME=QUERY")
    parser.add_argument("--out", required=True, help="directory for the CSV files")
    args = parser.parse_args()

    end = when(args.end) if args.end else datetime.datetime.now(datetime.timezone.utc).timestamp()
    if not args.since and not args.start:
        sys.exit("--since or --start")
    start = end - duration(args.since) if args.since else when(args.start)

    queries = {name: name for name in records()}
    if args.namespace:
        queries = {name: f'{name}{{namespace="{args.namespace}"}} or ({name} unless {name}{{namespace!=""}})' for name in queries}
    queries |= dict(q.split("=", 1) for q in args.query)

    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    manifest = {"prometheus": args.prometheus, "start": start, "end": end, "namespace": args.namespace, "queries": {}}
    for name, expr in queries.items():
        series = query_range(args.prometheus, expr, start, end, STEP)
        rows = write(out / f"{name.replace(':', '__')}.csv", series)
        manifest["queries"][name] = {"expr": expr, "series": len(series), "rows": rows}
        print(f"{len(series):4d} series {rows:7d} rows  {name}" + ("   (EMPTY)" if not series else ""))
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"\n{out}/: {len(queries)} CSV files and manifest.json")


if __name__ == "__main__":
    main()
