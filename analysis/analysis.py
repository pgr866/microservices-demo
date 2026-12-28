#!/usr/bin/env python3
"""What a campaign says about each hypothesis, with the tests that were fixed before measuring it (ADR 0032 and 0037).

    analysis/run.sh results/pilot/measures.csv

It reads measures.csv (campaign/results.py) and writes report.md and a figure for each hypothesis in results/<plan>/analysis/.

H1 has to show that two scenarios are the same: two one-sided tests (TOST) on the quotient of each round. H2, H3, H4a and H4c,
that they differ: an exact Mann-Whitney. Holm corrects the p within each hypothesis. H4b is only described.
"""
import csv
import math
import pathlib
import statistics
import sys

import matplotlib
import numpy as np
from scipy import stats

matplotlib.use("svg")
import matplotlib.pyplot as plt  # noqa: E402

LOW, HIGH = 0.90, 1.10      # the margin of H1 (ADR 0012)
ALPHA = 0.05
SECURITY, RESILIENCE = [("b", "a"), ("d", "c")], [("c", "a"), ("d", "b")]
# Each hypothesis: what it claims, its test, the experiment, its numbers, and the scenarios with the thing and without it.
HYPOTHESES = {
    "H1": ("The security doesn't make the shop slower nor dearer", "same", "e1", ["p95_ms", "cpu_ms_per_page"], SECURITY),
    "H2": ("The security stops the intruder", "differ", "e3i", ["got_in"], SECURITY),
    "H3": ("The limits protect from a noisy neighbor", "differ", "e3n", ["times_slower_p95"], SECURITY),
    "H4a": ("The resilience shortens the recovery", "differ", "e2", ["served_again_s", "pod_ready_s"], RESILIENCE),
    "H4b": ("What the security adds to the recovery", None, "e2", ["kyverno_ms", "served_again_s"], SECURITY),
    "H4c": ("The circuit breaker saves purchases in a gray failure", "differ", "e2b", ["failed_while_on"], [("c", "c-prime")]),
}
WHAT = {
    "p95_ms": "slowest pages, ms",
    "cpu_ms_per_page": "CPU for each page, ms",
    "got_in": "share of the attempts that read the carts",
    "times_slower_p95": "times slower the slowest pages with the neighbor",
    "served_again_s": "seconds until the user is served again",
    "pod_ready_s": "seconds until the new pod is ready",
    "kyverno_ms": "milliseconds of Kyverno with the new pod",
    "failed_while_on": "share of the purchases that failed",
}


def read(path):
    """measures.csv: the value of each round, by experiment, number and scenario. Infinite is worse than any that could be
    measured, and ranks last; an empty one is missing."""
    out = {}
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            if r["value"] and not r["step"] and r["experiment"] != "ref":
                out.setdefault((r["experiment"], r["measure"]), {}).setdefault(r["scenario"], {})[int(r["round"])] = float(r["value"])
    return out


def name(scenario):
    return scenario.upper().replace("-PRIME", "′")


# The tests

def quotients(found, more, less):
    """How many times more in one scenario than in the other, in each round that has both."""
    both = found.get(more, {}).keys() & found.get(less, {}).keys()
    return {n: found[more][n] / found[less][n] for n in sorted(both) if found[less][n]}


def interval(values):
    """The mean of some quotients and its 90 % interval, on their logarithms: twice and half are as far from 1. None if one
    is infinite, or if there is only one."""
    if len(values) < 2 or not all(math.isfinite(v) for v in values):
        return None
    logs = np.log(values)
    ends = stats.ttest_1samp(logs, 0).confidence_interval(0.90)
    return [math.exp(v) for v in (logs.mean(), ends.low, ends.high)]


def same(values):
    """TOST: the p of the mean of the quotients being out of the margin. Under 5 % is the same as its 90 % interval falling
    between 0.90 and 1.10."""
    logs = np.log(values)
    return max(stats.ttest_1samp(logs, math.log(LOW), alternative="greater").pvalue,
               stats.ttest_1samp(logs, math.log(HIGH), alternative="less").pvalue)


def differ(x, y):
    """Mann-Whitney, exactly: of all the ways of sharing the values out into two groups, how many are at least as far apart
    in rank as these two."""
    ranks = stats.rankdata(x + y)
    apart = lambda a, b, axis: abs(np.mean(a, axis=axis) - np.mean(b, axis=axis))
    return stats.permutation_test((ranks[:len(x)], ranks[len(x):]), apart, vectorized=True, alternative="greater", n_resamples=np.inf).pvalue


def holm(ps):
    """Holm: the smallest p, times how many there are; the next one, times one fewer; and never less than the one before."""
    out, highest = [0.0] * len(ps), 0.0
    for left, i in zip(range(len(ps), 0, -1), sorted(range(len(ps)), key=ps.__getitem__)):
        highest = out[i] = max(highest, min(1.0, left * ps[i]))
    return out


def verdicts(data, key):
    """Each comparison of a hypothesis: how much, p, p after Holm and the verdict."""
    _, test, experiment, measures, pairs = HYPOTHESES[key]
    out = []
    for measure, (more, less) in ((m, p) for m in measures for p in pairs):
        found = data.get((experiment, measure), {})
        x, y = (list(found.get(s, {}).values()) for s in (more, less))
        row = {"what": f"{WHAT[measure]}: {name(more)} against {name(less)}", "runs": f"{len(x)} and {len(y)}"}
        out.append(row)
        if test == "same":
            q = list(quotients(found, more, less).values())
            if not (ends := interval(q)):
                row["verdict"] = "not enough rounds"
                continue
            row["p"], row["outside"] = same(q), ends[1] >= HIGH or ends[2] <= LOW
            row["much"] = f"{times(ends)}; {sum(LOW < v < HIGH for v in q)} of {len(q)} rounds inside the margin"
        elif min(len(x), len(y)) < 2:
            row["verdict"] = "not enough runs"
        else:
            row["p"], row["much"] = differ(x, y), f"{number(statistics.median(x))} against {number(statistics.median(y))}"
            # With two against two, one way in three is as far apart as can be.
            if 2 / math.comb(len(x) + len(y), len(x)) >= ALPHA:
                row["verdict"] = "can't be shown with so few"
    tested = [r for r in out if "p" in r]
    for row, corrected in zip(tested, holm([r["p"] for r in tested])):
        row["holm"] = corrected
        if test == "same":
            row["verdict"] = "equivalent" if corrected < ALPHA else "not equivalent" if row["outside"] else "inconclusive"
        else:
            row.setdefault("verdict", "differ" if corrected < ALPHA else "not shown")
    return out


def factors(found):
    """The two factors, whether they mix, and the mesh: how many times more in each round. Described, with no verdict."""
    ba, dc, ca, db = (quotients(found, *pair) for pair in (*SECURITY, *RESILIENCE))
    return {"the security: B / A and D / C together": [math.sqrt(ba[n] * dc[n]) for n in ba.keys() & dc.keys()],
            "the resilience: C / A and D / B together": [math.sqrt(ca[n] * db[n]) for n in ca.keys() & db.keys()],
            "whether they mix: D / C over B / A, and 1 is that they don't": [dc[n] / ba[n] for n in ba.keys() & dc.keys()],
            "the mesh: A / A0": list(quotients(found, "a", "a0").values())}


# The report

def number(value):
    return "∞" if value == math.inf else f"{value:.0f}" if abs(value) >= 100 else f"{round(value, 3):.3g}"


def times(ends):
    return "× {:.3f} ({:.3f} to {:.3f})".format(*ends)


def chance(p):
    return "–" if p is None else "under 0.0001" if p < 0.0001 else f"{p:.4f}"


def table(head, lines):
    if not lines:
        return []
    return ["| " + " | ".join(head) + " |", "|" + " --- |" * len(head), *("| " + " | ".join(line) + " |" for line in lines), ""]


def report(data, plan):
    rounds = {n for found in data.values() for values in found.values() for n in values}
    text = [f"# The analysis of {plan}: {len(rounds)} rounds", ""]
    for key, (claim, test, experiment, measures, _) in HYPOTHESES.items():
        text += [f"## {key}. {claim}", ""]
        if test:
            text += table(["", "runs", "how much", "p", "after Holm", "verdict"],
                          [[r["what"], r["runs"], r.get("much", "–"), chance(r.get("p")), chance(r.get("holm")), f"**{r['verdict']}**"]
                           for r in verdicts(data, key)])
        text += table(["each scenario", "median", "from", "to", "runs"],
                      [[f"{WHAT[m]}: {name(s)}", *(number(f(v.values())) for f in (statistics.median, min, max)), str(len(v))]
                       for m in measures for s, v in sorted(data.get((experiment, m), {}).items())])
        if key in ("H1", "H3"):
            text += table(["described, with no verdict", "how many times (90 % interval)"],
                          [[f"{WHAT[m]}; {what}", times(ends)] for m in measures
                           for what, q in factors(data.get((experiment, m), {})).items() if (ends := interval(q))])
    return "\n".join(text)


def draw(data, key, where):
    """A dot for each round and the median as a line: of each scenario or, in H1, of each quotient, with the margin. A
    triangle at the top is an infinite value."""
    _, test, experiment, measures, pairs = HYPOTHESES[key]
    figure, axes = plt.subplots(1, len(measures), figsize=(4 * len(measures), 3.2), squeeze=False)
    for ax, measure in zip(axes[0], measures):
        found = data.get((experiment, measure), {})
        groups = {name(s): list(v.values()) for s, v in sorted(found.items())}
        title = WHAT[measure]
        if test == "same":
            groups = {f"{name(a)} / {name(b)}": list(quotients(found, a, b).values()) for a, b in pairs}
            title += ": the quotient of each round"
            ax.axhspan(LOW, HIGH, color="#efefef")
        top = 1.1 * max((v for values in groups.values() for v in values if math.isfinite(v)), default=1)
        for i, values in enumerate(groups.values()):
            for v in values:
                ax.plot(i, min(v, top), "o" if math.isfinite(v) else "^", color="#257de0", alpha=0.6)
            if values:
                ax.hlines(min(statistics.median(values), top), i - 0.25, i + 0.25, color="#191919")
        ax.set_xticks(range(len(groups)), list(groups))
        ax.set_title(title, fontsize=9)
        if test != "same":
            ax.set_ylim(0, 1.05 * top)
    figure.tight_layout()
    figure.savefig(where / f"{key}.svg")
    plt.close(figure)


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    path = pathlib.Path(sys.argv[1]).resolve()
    data, where = read(path), path.parent / "analysis"
    where.mkdir(exist_ok=True)
    text = report(data, path.parent.name)
    (where / "report.md").write_text(text)
    for key in HYPOTHESES:
        draw(data, key, where)
    print(text)


if __name__ == "__main__":
    main()
