#!/usr/bin/env python3
"""Take what the rules measured (rules.yaml) out of Prometheus, to CSV, before the cluster is destroyed.

    python3 observability/export.py http://localhost:9090 boutique-a 2026-12-01T13:00:00Z 2026-12-01T15:00:00Z <dir>

campaign/campaign.py runs it after each run. One file for each rule, with a value every 15 s, and a manifest.json that says
how many series each one gave: one with 0 isn't an error for Prometheus (fault 33). It leaves out the other scenarios, but
not what has no scenario (Kyverno, istiod, Cilium).
"""
import csv
import datetime
import json
import pathlib
import re
import sys
import urllib.parse
import urllib.request

RULES = pathlib.Path(__file__).resolve().parent / "rules.yaml"
STEP = 15       # s between values, as Prometheus reads and works out


def query(url, expr, start, end):
    """The series of a query between two moments, as {labels: [(time, value), ...]}."""
    params = urllib.parse.urlencode({"query": expr, "start": start, "end": end, "step": STEP})
    with urllib.request.urlopen(f"{url}/api/v1/query_range?{params}", timeout=120) as answer:
        found = json.load(answer)["data"]["result"]
    return {tuple(sorted((k, v) for k, v in s["metric"].items() if k != "__name__")): s["values"] for s in found}


def write(path, series):
    """A row for each series and moment, with a column for each label."""
    labels = sorted({k for key in series for k, _ in key})
    with path.open("w", newline="") as f:
        out = csv.writer(f)
        out.writerow(["time", "unix"] + labels + ["value"])
        for key in sorted(series):
            values = dict(key)
            for at, value in series[key]:
                iso = datetime.datetime.fromtimestamp(at, datetime.timezone.utc).isoformat().replace("+00:00", "Z")
                out.writerow([iso, f"{at:.3f}"] + [values.get(k, "") for k in labels] + [value])


def main():
    if len(sys.argv) != 6:
        sys.exit(__doc__)
    url, namespace, *times, out = sys.argv[1:]
    start, end = (datetime.datetime.fromisoformat(t).timestamp() for t in times)
    out = pathlib.Path(out)
    out.mkdir(parents=True, exist_ok=True)
    found = {}
    for rule in re.findall(r"^\s*- record:\s*(\S+)\s*$", RULES.read_text(), flags=re.MULTILINE):
        series = query(url, f'{rule}{{namespace="{namespace}"}} or ({rule} unless {rule}{{namespace!=""}})', start, end)
        write(out / f"{rule.replace(':', '__')}.csv", series)
        found[rule] = len(series)
    (out / "manifest.json").write_text(json.dumps({"namespace": namespace, "start": start, "end": end, "series": found}, indent=1) + "\n")


if __name__ == "__main__":
    main()
