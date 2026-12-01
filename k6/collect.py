#!/usr/bin/env python3
"""Split the logs of a run of k6 into its summaries and the witness's page loads.

run.sh keeps the log of each pod of a run in results/<run>/<role>.log, and how its container ended
in <role>.state (OOMKilled, exit code 137: killed for lack of memory). The log holds k6's own
messages, the line of JSON of each page load of the witness (witness.js), and at the end the
summary of the run (lib/run.js), a few lines for a person and one of JSON after the word SUMMARY.
This writes, next to each log:

    <role>-summary.json     the summary of k6: every metric and submetric of the run, exact
    <role>-requests.csv     the witness only: one row per page load (when asked, how long, answer)

and prints the summary of each role and k6's own warnings (a VU short, a push to Prometheus that
failed), which say whether k6 sent what it was asked to. Only the standard library of Python.

    python3 k6/collect.py results/<run>
"""
import csv
import datetime
import json
import pathlib
import re
import sys


def split(log):
    summary, requests, people, messages = None, [], [], []
    for line in log.read_text().splitlines():
        if line.startswith("SUMMARY "):
            summary = json.loads(line[len("SUMMARY "):])
        elif line.startswith('{"t":'):
            requests.append(json.loads(line))
        elif "{scenario:" in line or re.match(r"s\d\d |saturation: ", line):
            people.append(line)
        elif line.strip():
            messages.append(line)
    return summary, requests, people, messages


def iso(ms):
    t = datetime.datetime.fromtimestamp(ms / 1000, datetime.timezone.utc)
    return t.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    out = pathlib.Path(sys.argv[1])
    logs = sorted(out.glob("*.log"))
    if not logs:
        sys.exit(f"no logs in {out}")
    for log in logs:
        role = log.stem
        summary, requests, people, messages = split(log)
        print(f"== {role}")
        state = log.with_suffix(".state")
        if state.exists() and state.read_text().strip():
            end = json.loads(state.read_text())
            if end.get("exitCode") == 99:
                print("   k6 stopped at a threshold (exit code 99): the calibration's end past saturation")
            elif end.get("exitCode") != 0:
                print(f"   k6 ended with {end.get('reason')} (exit code {end.get('exitCode')})")
        if summary is None:
            print("   no summary: k6 didn't reach the end of the run")
        else:
            (out / f"{role}-summary.json").write_text(json.dumps(summary, indent=1) + "\n")
            for line in people:
                print(f"   {line}")
            # An iteration k6 didn't start for lack of a VU was never sent: the shop got less than
            # the rate asked, and looked better for it (fault 36). Such a run measures another rate.
            dropped = sum(v.get("count", 0) for k, v in summary["metrics"].items()
                          if k.startswith("dropped_iterations{scenario:") and "warmup" not in k)
            if dropped:
                print(f"   NOT VALID: k6 dropped {dropped:.0f} iterations, the shop didn't get the rate asked")
        if requests:
            with (out / f"{role}-requests.csv").open("w", newline="") as f:
                w = csv.writer(f)
                w.writerow(["time", "unix_ms", "ms", "phase", "step", "status", "error"])
                for r in requests:
                    w.writerow([iso(r["t"]), r["t"], r["ms"], r["phase"], r["step"], r["status"], r.get("error", "")])
            print(f"   {len(requests)} page loads in {role}-requests.csv")
        # k6's own messages: what it couldn't do (VUs short, pushes refused) and why it stopped.
        for line in messages[:10]:
            print(f"   k6: {line}")
        if len(messages) > 10:
            print(f"   k6: ... {len(messages) - 10} more in {log.name}")


if __name__ == "__main__":
    main()
