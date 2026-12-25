#!/usr/bin/env python3
"""What a campaign says about each hypothesis: a table for each one, made from its files and never by hand.

    python3 campaign/tables.py campaign/pilot.toml

It reads measures.csv and prints, and writes to results/<plan>/tables.md, the numbers of each scenario, round by round,
its comparisons, always within the same round, and what the hours did to scenario A. The tests and the intervals are in
analysis/, which uses the same reading and the same comparisons.
"""
import argparse
import pathlib
import statistics
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "campaign"))
import campaign  # noqa: E402
import results  # noqa: E402

# What is compared: the scenario with it, the one without it, and what it is.
MESH, SECURITY, RESILIENCE, BREAKER = [("a", "a0", "the mesh")], [("b", "a", "the security"), ("d", "c", "the security, with resilience")], \
    [("c", "a", "the resilience"), ("d", "b", "the resilience, with security")], [("c", "c-prime", "the circuit breaker")]
# Each hypothesis, the experiment that tests it, and its numbers: which one, what it is, whether the comparison is a
# quotient (how many times) or a difference (how much more), and what is compared.
TABLES = [
    ("H1", "The security doesn't make the shop slower nor dearer", "e1", [
        ("p95_ms", "slowest pages at the rate of the campaign, ms", "quotient", SECURITY + MESH),
        ("cpu_ms_per_page", "CPU for each page, ms", "quotient", SECURITY + MESH),
        ("throttled_most", "share of the periods in which its limit stopped the container that it stops most", None, []),
    ]),
    ("H2", "The security stops the intruder", "e3i", [
        ("got_in", "share of the attempts that read the cart", "difference", SECURITY),
        ("stopped_by_network_policy", "1 if a NetworkPolicy stopped it", None, []),
    ]),
    ("H3", "The limits protect from a noisy neighbor", "e3n", [
        ("times_slower_p95", "times slower the slowest pages while it was on", "quotient", SECURITY),
        ("before_p95_ms", "slowest pages before it, ms", None, []),
        ("while_on_p95_ms", "slowest pages while it was on, ms", None, []),
        ("neighbor_cpu", "CPU that it used", None, []),
        ("quiet_throttled_most", "share of the periods in which its limit stopped the container that it stops most, before it", None, []),
    ]),
    ("H4a", "The resilience shortens the recovery", "e2", [
        ("served_again_s", "seconds until the user is served again", "difference", RESILIENCE),
        ("purchases_failed", "purchases that failed", "difference", RESILIENCE),
        ("pod_ready_s", "seconds until the new pod is ready", "difference", RESILIENCE),
    ]),
    ("H4b", "What the security adds to the recovery", "e2", [
        ("served_again_s", "seconds until the user is served again", "difference", SECURITY),
        ("pod_ready_s", "seconds until the new pod is ready", "difference", SECURITY),
        ("kyverno_ms", "milliseconds that Kyverno took with the new pod; nobody asks it in A and C", "difference", SECURITY),
        ("injection_ms", "milliseconds that istiod took to add its proxy, the same in the four", None, []),
    ]),
    ("H4c", "The circuit breaker saves purchases in a gray failure", "e2b", [
        ("failed_while_on", "share of the purchases that failed while it was on", "difference", BREAKER + RESILIENCE),
        ("served_again_after_end_s", "seconds after its end until the user is served as before", "difference", BREAKER),
        ("ejected", "replicas that the circuit breaker took out", None, []),
    ]),
]
HOURS = [("load_p50_ms", "half of the pages, ms"), ("load_p95_ms", "slowest pages, ms"), ("quiet_cpu_ms_per_page", "CPU for each page, ms"),
         ("times_slower_p95", "times slower, with no neighbor"), ("apiserver_mib", "API server, MiB"), ("prometheus_mib", "Prometheus, MiB"),
         ("argocd_mib", "Argo CD, MiB"), ("machine_free_mib", "least free memory, MiB")]


def number(value):
    """Short, and as precise as it is worth."""
    if value is None:
        return ""
    return f"{value:.0f}" if abs(value) >= 100 else f"{round(value, 3):.3g}"


class Measures:
    """measures.csv, by experiment, measure, scenario and round."""

    def __init__(self, path):
        self.all = [r for r in results.rows(path) if r["value"] != ""]
        self.rounds = sorted({int(r["round"]) for r in self.all if r["experiment"] != "ref"})

    def of(self, experiment, name, step=""):
        out = {}
        for r in self.all:
            if (r["experiment"], r["measure"], r["step"]) == (experiment, name, step):
                out.setdefault(r["scenario"], {})[int(r["round"])] = float(r["value"])
        return out


def compare(found, more, less, how):
    """Two scenarios, in each round in which there are both."""
    out = {}
    for n in found.get(more, {}):
        if n in found.get(less, {}):
            a, b = found[more][n], found[less][n]
            if how == "difference":
                out[n] = a - b
            elif a and b:
                out[n] = a / b
    return out


def table(head, lines):
    return ["| " + " | ".join(head) + " |", "|" + "|".join([" --- "] + [" ---: "] * (len(head) - 1)) + "|",
            *("| " + " | ".join(line) + " |" for line in lines), ""]


def hypotheses(data):
    """The text of each table."""
    text = []
    head = [f"round {n}" for n in data.rounds]
    for name, claim, experiment, numbers in TABLES:
        if any(data.of(experiment, measure) for measure, *_ in numbers):
            text += [f"## {name}. {claim}", ""]
        for measure, what, how, pairs in numbers:
            found = data.of(experiment, measure)
            if not found:
                continue
            lines = []

            def add(label, values):
                middle = statistics.median(values.values()) if values else None
                lines.append([label, *(number(values.get(n)) for n in data.rounds), number(middle)])

            for scenario in sorted(found):
                add(scenario.upper().replace("-PRIME", "′"), found[scenario])
            for more, less, why in pairs:
                sign = "/" if how == "quotient" else "−"
                if compared := compare(found, more, less, how):
                    add(f"{more.upper()} {sign} {less.upper()}: {why}".replace("-PRIME", "′"), compared)
            text += [f"**{what[0].upper() + what[1:]}**", "", *table(["", *head, "median"], lines)]
    return text


def hours(data):
    """The reference runs, A with no fault: what the hours did to the same thing."""
    runs = sorted({(int(r["position"]), r["run"]) for r in data.all if r["experiment"] == "ref"})
    value = {(r["run"], r["measure"]): float(r["value"]) for r in data.all if r["experiment"] == "ref" and r["step"] == ""}
    lines = [[what, *(number(value.get((run, measure))) for _, run in runs)] for measure, what in HOURS]
    return ["## What the hours did: scenario A with no fault", "", *table(["", *(run for _, run in runs)], lines)] if runs else []


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("plan", help="the plan of the campaign (campaign/pilot.toml)")
    parser.add_argument("--out", default="results", help="where the results are (results)")
    args = parser.parse_args()
    plan = campaign.read_plan(args.plan)
    out, cells = pathlib.Path(args.out).resolve() / plan["name"], campaign.cells(plan)
    index = results.write_index(out, plan, cells)
    data = Measures(out / "measures.csv")
    missing = sum(r["status"] == "missing" for r in index)
    text = [f"# {plan['name']}: {len(cells) - missing} runs of {len(cells)}" + (f", {missing} MISSING" if missing else ""), "",
            *hypotheses(data), *hours(data)]
    (out / "tables.md").write_text("\n".join(text))
    print("\n".join(text))
    print(f"In {out}/tables.md")


if __name__ == "__main__":
    main()
