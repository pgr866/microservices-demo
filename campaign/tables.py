#!/usr/bin/env python3
"""What a campaign says about each hypothesis: a table for each one, made from its files and never by hand.

    python3 campaign/tables.py campaign/pilot.toml                                  # the tables
    python3 campaign/tables.py campaign/pilot.toml --prometheus http://127.0.0.1:9090       # and checks them

It reads measures.csv, which results.py wrote from the files of the runs that count, and writes
results/<plan>/tables/tables.md, which is also what it prints, and tables.csv, the same with a row per number:

- For each hypothesis, its numbers in each scenario, round by round, and its comparisons: two scenarios that
  differ in one thing, within the same round, since a round is what changes together with the hours.
- How much a number varies from one round to another, with nothing changed but the deployment, and whether what
  is compared is further apart than that. The middle is the median; the spread, the standard deviation.
- For H1, which has to show that two scenarios are the same and not that they differ, how often a campaign of so
  many rounds would manage to, if it varied as much as this one (ADR 0012).
- Scenario A with no fault, at the beginning, at the end of each round and at the end: what the hours did.

With --prometheus, the numbers of each run are worked out again from the CSV of observability/export.py and from the
raw counters of Prometheus, and it says how far apart they are. Prometheus keeps a week, and nothing once
its pod is gone. It isn't the analysis of the campaign (ranks, intervals): only what there is to analyse.

Only the standard library of Python. Exit code: 1 if a check doesn't agree.
"""
import argparse
import math
import pathlib
import random
import statistics
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
for folder in ("campaign", "chaos", "observability"):
    sys.path.insert(0, str(ROOT / folder))
import campaign  # noqa: E402
import export  # noqa: E402
import results  # noqa: E402
from inject import seconds, when  # noqa: E402
from results import load, rows, series, within  # noqa: E402

MARGIN = 0.10           # of H1, either way (ADR 0012)
DRAWS = 20000           # campaigns drawn for each power
# The t of a 90 % interval (two one-sided tests at 5 %), for 1 to 19 degrees of freedom.
T95 = [6.314, 2.920, 2.353, 2.132, 2.015, 1.943, 1.895, 1.860, 1.833, 1.812, 1.796, 1.782, 1.771, 1.761, 1.753, 1.746, 1.740, 1.734, 1.729]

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
        ("admission_ms", "milliseconds to create the pod, its admission included, where the API server is one", "difference", SECURITY),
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
        self.all = [r for r in rows(path) if r["value"] != ""]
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


def spread(groups, relative):
    """How much the same thing varies from one round to another: the deviation within each group, all of them
    together. Relative, as a share of the value; its degrees of freedom."""
    change = math.log if relative else float
    # A number that was worse than any that could be measured (infinite) varies by nothing that can be said.
    groups = [[v for v in g if math.isfinite(v)] for g in groups]
    groups = [[change(v) for v in g] for g in groups if len(g) > 1 and (not relative or min(g) > 0)]
    free = sum(len(g) - 1 for g in groups)
    if not free:
        return None, 0
    return math.sqrt(sum((v - statistics.fmean(g)) ** 2 for g in groups for v in g) / free), free


def power(n, deviation, gap, draws=DRAWS):
    """How often n rounds show that a quotient is within the margin, if its logarithm is gap on average and varies by
    deviation from one to another: the share of campaigns, drawn, whose 90 % interval fits in it."""
    draw, margin, inside = random.Random(n), math.log(1 + MARGIN), 0
    for _ in range(draws):
        sample = [draw.gauss(gap, deviation) for _ in range(n)]
        middle, half = statistics.fmean(sample), T95[n - 2] * statistics.stdev(sample) / math.sqrt(n)
        inside += -margin < middle - half and middle + half < margin
    return inside / draws


def table(head, lines):
    return ["| " + " | ".join(head) + " |", "|" + "|".join([" --- "] + [" ---: "] * (len(head) - 1)) + "|",
            *("| " + " | ".join(line) + " |" for line in lines), ""]


def hypotheses(data):
    """The text of each table, and its rows for tables.csv."""
    text, out = [], []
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
                out.extend({"hypothesis": name, "measure": measure, "what": label, "round": n, "value": round(v, 4)} for n, v in values.items())

            for scenario in sorted(found):
                add(scenario.upper().replace("-PRIME", "′"), found[scenario])
            for more, less, why in pairs:
                sign = "/" if how == "quotient" else "−"
                if compared := compare(found, more, less, how):
                    add(f"{more.upper()} {sign} {less.upper()}: {why}".replace("-PRIME", "′"), compared)
            text += [f"**{what[0].upper() + what[1:]}**", "", *table(["", *head, "median"], lines)]
    return text, out


def variation(data):
    """How far apart two rounds of the same thing are, against how far apart what is compared is."""
    lines = []
    for name, _, experiment, numbers in TABLES:
        measure, what, how, pairs = numbers[0]
        found = data.of(experiment, measure)
        relative = how == "quotient"
        within_one, free = spread([list(v.values()) for v in found.values()], relative)
        for more, less, _ in pairs:
            if not free or not compare(found, more, less, how):         # a single round says nothing of what varies
                continue
            a, b = list(found[more].values()), list(found[less].values())
            apart = "yes" if min(a) > max(b) or min(b) > max(a) else "no"
            gap = statistics.median(compare(found, more, less, how).values())
            lines.append([name, f"{more.upper()} and {less.upper()}".replace("-PRIME", "′"), ("× " if relative else "") + number(gap),
                          f"{100 * within_one:.1f} %" if relative else number(within_one), str(free), apart])
    return [] if not lines else ["## How much a number varies, and whether what is compared is further apart", "",
            "The spread is that of the same scenario from one round to another, all the scenarios of the experiment together. Apart: "
            "every value of one is over, or under, every value of the other.", "",
            *table(["", "compared", "difference", "spread", "degrees of freedom", "apart"], lines)]


def rounds_needed(data):
    """H1: how often so many rounds would show that the security costs less than the margin."""
    text = ["## Rounds that H1 asks for", "", "How often a campaign of so many rounds would show that the quotient is within "
            f"{100 * MARGIN:.0f} %, if the security costs what it did here, and varied as much. The spread of the quotients of a round, and, "
            "if it were that of two runs that have nothing to do with each other, which is what there would be if the rounds didn't "
            "change both alike.", ""]
    lines = []
    for measure, what, how, _ in TABLES[0][3][:2]:
        found = data.of("e1", measure)
        quotients = {pair: [math.log(v) for v in compare(found, *pair, how).values()] for pair in (("b", "a"), ("d", "c"))}
        if any(len(q) < 2 for q in quotients.values()):
            continue
        one, _ = spread([[math.exp(v) for v in q] for q in quotients.values()], True)
        alone, _ = spread([list(v.values()) for v in found.values()], True)
        for pair, logs in quotients.items():
            gap = statistics.fmean(logs)
            for label, deviation in (("as here", one), ("unrelated", alone * math.sqrt(2))):
                lines.append([f"{what.split(',')[0]}, {pair[0].upper()} / {pair[1].upper()}", f"{100 * (math.exp(gap) - 1):+.1f} %", label,
                              f"{100 * deviation:.1f} %", *(f"{100 * power(n, deviation, gap):.0f} %" for n in (3, 5, 8, 10))])
    return text + table(["", "cost", "", "spread", "3 rounds", "5", "8", "10"], lines) if lines else []


def hours(data):
    """The reference runs, A with no fault: what the hours did to the same thing."""
    runs = sorted({(int(r["position"]), r["run"]) for r in data.all if r["experiment"] == "ref"})
    value = {(r["run"], r["measure"]): float(r["value"]) for r in data.all if r["experiment"] == "ref" and r["step"] == ""}
    lines = [[what, *(number(value.get((run, measure))) for _, run in runs)] for measure, what in HOURS]
    return ["## What the hours did: scenario A with no fault", "", *table(["", *(run for _, run in runs)], lines)] if runs else []


# The checks

def counted(points):
    """What a rule that counts the last minute counted over the whole run: its points a minute apart, so that nothing
    is counted twice."""
    at, out, last = {}, 0, -math.inf
    for p in points:
        at[p["unix"]] = at.get(p["unix"], 0) + p["value"]
    for moment in sorted(at):
        if moment - last >= 59:
            out, last = out + at[moment], moment
    return out


class Prometheus:
    def __init__(self, url):
        self.url = url

    def one(self, query, at):
        """The sum of what a query gives at a moment; None if it is empty."""
        found = export.query_range(self.url, query, at, at, 15)
        return sum(float(points[0][1]) for points in found.values()) if found else None


def checks(where, plan, cell, server):
    """Each number of a run, three times: from its files, from the CSV and from the raw counters of Prometheus."""
    ran = load(where / "run.json")
    start, end, experiment, name = when(ran["start"]), when(ran["end"]), cell["experiment"], where.name
    length = int(end - start) + 60
    if ran["rates"] and server.one(f'max_over_time(k6_http_reqs_total{{run="{name}"}}[{length}s])', end + 30) is None:
        return [("a run that Prometheus still has", 0, 1, None, 0)]
    out = [("a run that Prometheus still has", 0, 1, None, 1)] if ran["rates"] else []
    # deriv, the slope of the readings there are, and not rate, which carries it on to the ends of the window: the
    # kubelet reads a container every 15 to 20 s, and up to the end of the window there is a piece without any.
    minutes = lambda rule, **labels: counted(p for p in series(where, rule) if all(p[k] == v for k, v in labels.items()))
    for role in ran["rates"]:
        summary = load(where / f"{role}-summary.json")["metrics"]
        out.append((f"requests that failed, {role}", 0, summary["http_req_failed"]["passes"], minutes("namespace_role:k6_requests_failed:increase1m", role=role),
                    server.one(f'max_over_time(k6_http_reqs_total{{run="{name}", role="{role}", expected_response="false"}}[{length}s])', end + 30) or 0))
        out.append((f"requests sent, {role}", 0.02, summary["http_reqs"]["count"], None,
                    server.one(f'max_over_time(k6_http_reqs_total{{run="{name}", role="{role}"}}[{length}s])', end + 30)))
    if experiment == "e1":
        began = when(load(where / "calibration.state")["startedAt"]) + seconds(plan["load"]["warmup"])
        each = seconds(cell["step"])
        for i, step in enumerate(load(where / "calibration-summary.json")["steps"]):
            since, until = began + i * each + results.SETTLE, began + (i + 1) * each
            curve = [p["value"] for p in within(series(where, "namespace_role:k6_request_duration_milliseconds:p95_rate1m"), since + 75, until + 15)]
            out.append(("slowest pages of a step, ms", 0.12, step["p95"], statistics.fmean(curve) if curve else None, server.one(
                f'1000 * histogram_quantile(0.95, sum(rate(k6_http_req_duration_seconds{{run="{name}"}}[{int(until - since)}s])))', until)))
            found = results.consumption(where, since + 60, until, step["rate"])
            out.append(("CPU of a step", 0.08, found["cpu"], None, server.one(
                f'sum(deriv(container_cpu_usage_seconds_total{{namespace="{ran["namespace"]}", container!="", container!="POD"}}'
                f'[{int(until - since)}s]))', until)))
    if experiment == "e2":
        fault, cost = load(where / "fault.json"), load(where / "mttr.json")
        pods = {p["pod"]: p["ready_s"] for p in cost["new_pods"]}
        seen = {p["pod"]: p["value"] for p in series(where, "namespace_deployment_pod:time_to_ready:seconds")}
        for pod, took in pods.items():
            out.append(("seconds until the new pod was ready", 0, took, seen.get(pod), server.one(
                f'max_over_time(kube_pod_status_ready_time{{pod="{pod}"}}[10m]) - max_over_time(kube_pod_created{{pod="{pod}"}}[10m])', when(fault["start"]) + 180)))
    if experiment == "e2b":
        found = results.gray(where, None, None, None)
        out.append(("replicas ejected", 0, found["ejected"] or 0, found["ejected"], server.one(
            f'max(max_over_time(envoy_cluster_outlier_detection_ejections_active{{namespace="{ran["namespace"]}", '
            f'cluster_name=~"outbound.*productcatalogservice.*"}}[{length}s]))', end) or 0))
    if experiment == "e3n":
        fault = load(where / "fault.json")
        since, until = when(fault["start"]), when(fault["end"])
        used = [p["value"] for p in within(series(where, "namespace_pod_container:cpu_usage_seconds:rate1m"), since + 75, until) if p["container"] == "stress"]
        out.append(("CPU of the neighbor", 0.08, fault["used_cpu"], statistics.fmean(used) if used else None, server.one(
            f'sum(deriv(container_cpu_usage_seconds_total{{namespace="{ran["namespace"]}", container="stress"}}[{int(until - since - 15)}s]))', until)))
    if experiment == "e3i":
        tries = load(where / "fault.json")["attempts"]
        dropped = sum(t.get("packets_dropped", 0) for t in tries)
        seen = minutes("node_direction:cilium_drops_policy_denied:increase1m")
        # Other pods are dropped packets too, at any moment: only whether there were any.
        out.append(("a NetworkPolicy dropped packets of the intruder", 0, int(dropped > 0), int(seen >= dropped > 0), None))
    return out


def check(out, plan, cells, server):
    """Every run that counts, and the largest difference of each number."""
    found, wrong = {}, []
    index = {r["directory"]: r for r in rows(out / "index.csv") if r["status"] == "valid"}
    of = {c["id"]: c for c in cells}
    for name, r in index.items():
        for what, tolerance, files, exported, raw in checks(out / name, plan, of[r["run"]], server):
            line = found.setdefault(what, {"runs": set(), "numbers": 0, "csv": None, "prometheus": None, "tolerance": tolerance})
            line["runs"].add(name)
            line["numbers"] += 1
            for source, other in (("csv", exported), ("prometheus", raw)):
                if other is None:
                    continue
                gap = abs(other - files) / max(abs(files), 1e-9) if tolerance else abs(other - files)
                line[source] = max(line[source] or 0, gap)
                if gap > tolerance + 1e-9:
                    wrong.append(f"{name}: {what}: {number(files)} in its files, {number(other)} in {source}")
    share = lambda line, source: "" if line[source] is None else f"{100 * line[source]:.1f} %" if line["tolerance"] else number(line[source])
    lines = [[what, str(len(v["runs"])), str(v["numbers"]), share(v, "csv"), share(v, "prometheus"),
              f"{100 * v['tolerance']:.0f} %" if v["tolerance"] else "none"] for what, v in sorted(found.items())]
    return ["## The same numbers, in the CSV and in Prometheus", "", "The largest difference with the files of the run, of all the runs.", "",
            *table(["", "runs", "numbers", "CSV", "Prometheus", "allowed"], lines), *(f"- {w}" for w in wrong), ""], wrong


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("plan", help="the plan of the campaign (campaign/pilot.toml)")
    parser.add_argument("--out", default="results", help="where the results are (results)")
    parser.add_argument("--prometheus", help="check the numbers against this one too, http://127.0.0.1:9090")
    args = parser.parse_args()
    plan = campaign.read_plan(args.plan)
    out, cells = pathlib.Path(args.out).resolve() / plan["name"], campaign.cells(plan)
    index = results.write_index(out, plan, cells)
    data = Measures(out / "measures.csv")
    text, numbers = hypotheses(data)
    missing = sum(r["status"] == "missing" for r in index)
    text = [f"# {plan['name']}: {len(cells) - missing} runs of {len(cells)}" + (f", {missing} MISSING" if missing else ""), "",
            *text, *variation(data), *rounds_needed(data), *hours(data)]
    wrong = []
    if args.prometheus:
        checked, wrong = check(out, plan, cells, Prometheus(args.prometheus))
        text += checked
    (out / "tables").mkdir(exist_ok=True)
    (out / "tables/tables.md").write_text("\n".join(text))
    results.write(out / "tables/tables.csv", ["hypothesis", "measure", "what", "round", "value"], numbers)
    print("\n".join(text))
    print(f"In {out}/tables")
    sys.exit(1 if wrong else 0)


if __name__ == "__main__":
    main()
