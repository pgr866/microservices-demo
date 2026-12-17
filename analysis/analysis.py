#!/usr/bin/env python3
"""What a campaign says about each hypothesis, with the tests that were fixed before measuring it (ADR 0032).

    analysis/run.sh results/pilot/measures.csv                  # in its image, which has numpy, scipy and matplotlib
    python3 analysis/analysis.py <measures.csv> [--out <folder>]

It reads measures.csv, which campaign/results.py wrote from the files of the runs that count (never Grafana), with
the same reading and the same comparisons as campaign/tables.py, and writes in results/<plan>/analysis/:

- report.md: what each test can say with so many rounds, and then each hypothesis, its comparisons and its verdict.
- results.csv: the same, a row for each test, with its numbers unrounded.
- <hypothesis>.svg: the values of each scenario, round by round.

The tests (ADR 0032): H1 has to show that two scenarios are the same, with two one-sided tests on the quotient of each
round (TOST, the margin of ADR 0012), and next to it the same question with no assumption about the shape; the others
ask whether two scenarios differ, with an exact Mann-Whitney, and Holm within each hypothesis. Every comparison says
how much, with its interval and how much that interval really covers. H4b has no p: how much at most. The aligned
rank ANOVA (ART), for the two factors and their interaction, only for the latency and the CPU.

Exit code: 1 if measures.csv can't be read.
"""
import argparse
import math
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "campaign"))
sys.path.insert(0, str(ROOT / "analysis"))
import figures  # noqa: E402
import stats  # noqa: E402
import tables  # noqa: E402
from results import rows, write  # noqa: E402

LOW, HIGH = math.log(0.90), math.log(1.10)     # the margin of H1, 0.90 to 1.10 (ADR 0012), on the logarithms
ALPHA = stats.ALPHA
# Whether a number is compared as how many times (on its logarithm) or as how much more: as campaign/tables.py does.
HOW = {measure: how for _, _, _, numbers in tables.TABLES for measure, _, how, _ in numbers if how}
# Each hypothesis, its test and its comparisons, fixed before measuring (ADR 0032): the experiment, the number, the
# scenario with the thing and the one without it, and what the thing is. A family for Holm is a hypothesis.
FAMILIES = [
    ("H1", "The security doesn't make the shop slower nor dearer", "tost", [
        ("e1", "p95_ms", "b", "a", "the security"), ("e1", "p95_ms", "d", "c", "the security, with resilience"),
        ("e1", "cpu_ms_per_page", "b", "a", "the security"), ("e1", "cpu_ms_per_page", "d", "c", "the security, with resilience")]),
    ("H2", "The security stops the intruder", "mann-whitney", [
        ("e3i", "got_in", "b", "a", "the security"), ("e3i", "got_in", "d", "c", "the security, with resilience")]),
    ("H3", "The limits protect from a noisy neighbor", "mann-whitney", [
        ("e3n", "times_slower_p95", "b", "a", "the security"), ("e3n", "times_slower_p95", "d", "c", "the security, with resilience")]),
    ("H4a", "The resilience shortens the recovery", "mann-whitney", [
        ("e2", "served_again_s", "c", "a", "the resilience"), ("e2", "served_again_s", "d", "b", "the resilience, with security"),
        ("e2", "pod_ready_s", "c", "a", "the resilience"), ("e2", "pod_ready_s", "d", "b", "the resilience, with security")]),
    ("H4b", "What the security adds to the recovery", "interval", [
        ("e2", "kyverno_ms", "b", "a", "the security"), ("e2", "kyverno_ms", "d", "c", "the security, with resilience"),
        ("e2", "served_again_s", "b", "a", "the security"), ("e2", "served_again_s", "d", "c", "the security, with resilience")]),
    ("H4c", "The circuit breaker saves purchases in a gray failure", "mann-whitney", [
        ("e2b", "failed_while_on", "c", "c-prime", "the circuit breaker")]),
]
MESH = [("e1", "p95_ms", "a", "a0", "the mesh"), ("e1", "cpu_ms_per_page", "a", "a0", "the mesh")]   # described, no verdict
ART = [("H1", "e1", "p95_ms"), ("H1", "e1", "cpu_ms_per_page"), ("H3", "e3n", "times_slower_p95")]
WHAT = {measure: what for _, _, _, numbers in tables.TABLES for measure, what, _, _ in numbers}
FIELDS = ["hypothesis", "test", "experiment", "measure", "comparison", "what", "n", "m", "estimate", "low", "high", "coverage",
          "superiority", "p", "p_holm", "verdict", "note"]


def name(scenario):
    return scenario.upper().replace("-PRIME", "′")


def quotient(measure):
    return HOW.get(measure) == "quotient"


def shown(value, ratio=False):
    """A number as the report writes it; a quotient, as how many times."""
    if value is None:
        return "–"
    if ratio:
        return "∞" if value == math.inf else f"{value:.3f}"
    return tables.number(value).replace("inf", "∞")


def back(value, ratio):
    """From the logarithm back to how many times, for a number compared as a quotient."""
    return None if value is None else math.exp(value) if ratio else value


def logs(values, ratio):
    return [math.log(v) if v > 0 else -math.inf for v in values] if ratio else list(values)


class Campaign:
    """measures.csv, read as campaign/tables.py reads it, and what is missing from it."""

    def __init__(self, path):
        self.data = tables.Measures(path)
        everything = rows(path)
        self.rounds = self.data.rounds
        self.sessions = {int(r["round"]): int(r["session"]) for r in everything if r["experiment"] != "ref"}
        self.empty = {}
        for r in everything:
            if r["value"] == "":
                self.empty.setdefault((r["experiment"], r["measure"], r["scenario"]), set()).add(int(r["round"]))

    def of(self, experiment, measure):
        return self.data.of(experiment, measure)

    def lacking(self, experiment, measure, found, *scenarios):
        """The rounds of the campaign without a number of these scenarios, and why: no run that counts, or one whose
        number is empty."""
        out = []
        for s in scenarios:
            empty = self.empty.get((experiment, measure, s), set())
            gone = [n for n in self.rounds if n not in found.get(s, {}) and n not in empty]
            if empty:
                out.append(f"{name(s)}, empty in round {', '.join(map(str, sorted(empty)))}")
            if gone:
                out.append(f"{name(s)}, no run in round {', '.join(map(str, gone))}")
        return out


def test_difference(campaign, experiment, measure, more, less, what):
    """Mann-Whitney and Hodges-Lehmann of one comparison; quotients on their logarithms."""
    found, ratio = campaign.of(experiment, measure), quotient(measure)
    x, y = list(found.get(more, {}).values()), list(found.get(less, {}).values())
    row = {"experiment": experiment, "measure": measure, "comparison": f"{name(more)} {'/' if ratio else '−'} {name(less)}",
           "what": what, "n": len(x), "m": len(y), "note": "; ".join(campaign.lacking(experiment, measure, found, more, less))}
    if not x or not y:
        return {**row, "verdict": "no numbers"}
    lx, ly = logs(x, ratio), logs(y, ratio)
    shift, test = stats.hodges_lehmann(lx, ly), stats.mann_whitney(lx, ly)
    return {**row, "estimate": back(shift["estimate"], ratio), "low": back(shift["low"], ratio), "high": back(shift["high"], ratio),
            "coverage": shift["coverage"], "superiority": stats.superiority(x, y), "p": test["p"], "smallest": test["smallest"]}


def test_same(campaign, experiment, measure, more, less, what):
    """TOST on the logarithms of the quotients of each round, and the same question with no assumption about the shape."""
    found = campaign.of(experiment, measure)
    quotients = tables.compare(found, more, less, "quotient")
    values = [math.log(v) for v in quotients.values() if v > 0]
    row = {"experiment": experiment, "measure": measure, "comparison": f"{name(more)} / {name(less)}", "what": what,
           "n": len(values), "m": len(values), "note": "; ".join(campaign.lacking(experiment, measure, found, more, less))}
    found_tost, found_sign = stats.tost(values, LOW, HIGH), stats.all_inside(values, LOW, HIGH)
    if found_tost is None:
        return {**row, "verdict": "no numbers" if not values else f"can't with {len(values)} round"}, found_sign
    return {**row, "estimate": math.exp(found_tost["mean"]), "low": math.exp(found_tost["low"]), "high": math.exp(found_tost["high"]),
            "coverage": 0.90, "p": found_tost["p"], "outside": found_tost["outside"]}, found_sign


def family(campaign, hypothesis, test, comparisons):
    """The comparisons of a hypothesis, Holm within it, and the verdict of each."""
    out, companions = [], []
    for c in comparisons:
        if test == "tost":
            row, sign = test_same(campaign, *c)
            companions.append(sign)
        else:
            row = test_difference(campaign, *c)
        out.append({"hypothesis": hypothesis, "test": test, **row})
    if test == "interval":
        for row in out:
            row["p"] = None
            if "estimate" not in row:
                continue
            if row["coverage"] == 1 and row["low"] == -math.inf and row["high"] == math.inf:
                row["verdict"] = f"can't with {row['n']} v {row['m']}"
            else:
                row["verdict"] = "no upper end" if row["high"] == math.inf else f"at most {shown(row['high'])}"
        return out
    for row, adjusted in zip(out, stats.holm([row.get("p") for row in out])):
        row["p_holm"] = adjusted
    if test == "tost":
        for row, sign in zip(out, companions):
            if "p" in row:
                row["verdict"] = "equivalent" if row["p_holm"] < ALPHA else "not equivalent" if row.pop("outside") else "inconclusive"
            if sign:
                said = sign["p"] < ALPHA
                row["sign"] = sign
                if sign["n"] < 5:
                    row["note"] = "; ".join(filter(None, [row["note"], f"without a shape, {sign['inside']} of {sign['n']} inside: it needs five"]))
                elif said != (row.get("verdict") == "equivalent"):
                    row["note"] = "; ".join(filter(None, [row["note"], f"without a shape, {sign['inside']} of {sign['n']} inside "
                                                                      f"(p {sign['p']:.3f}): the two disagree"]))
        return out
    ps = [row["smallest"] for row in out if "smallest" in row]
    possible = bool(ps) and min(ps) * len(ps) < ALPHA
    for row in out:
        if "p" not in row:
            continue
        if not possible or row["smallest"] >= ALPHA:
            row["verdict"] = f"can't with {row['n']} v {row['m']}"
        else:
            row["verdict"] = "differ" if row["p_holm"] < ALPHA else "not shown"
    return out


def described(campaign, experiment, measure, more, less, what):
    """A comparison with no hypothesis: the quotient of each round, its mean and its 90 % interval."""
    found = campaign.of(experiment, measure)
    values = [math.log(v) for v in tables.compare(found, more, less, "quotient").values() if v > 0]
    found_interval = stats.interval(values)
    row = {"hypothesis": "H1", "test": "described", "experiment": experiment, "measure": measure, "comparison": f"{name(more)} / {name(less)}",
           "what": what, "n": len(values), "m": len(values), "verdict": "described"}
    if found_interval:
        row.update(estimate=math.exp(found_interval["mean"]), low=math.exp(found_interval["low"]), high=math.exp(found_interval["high"]), coverage=0.90)
    return row


def main_effect(campaign, measure):
    """The security as one thing: in each round, the mean of the logarithms of B / A and D / C, with its interval."""
    found = campaign.of("e1", measure)
    ba, dc = tables.compare(found, "b", "a", "quotient"), tables.compare(found, "d", "c", "quotient")
    values = [(math.log(ba[n]) + math.log(dc[n])) / 2 for n in ba if n in dc and ba[n] > 0 and dc[n] > 0]
    found_interval = stats.interval(values)
    row = {"hypothesis": "H1", "test": "described", "experiment": "e1", "measure": measure, "comparison": "B / A and D / C",
           "what": "the security, both pairs together", "n": len(values), "m": len(values), "verdict": "described"}
    if found_interval:
        row.update(estimate=math.exp(found_interval["mean"]), low=math.exp(found_interval["low"]), high=math.exp(found_interval["high"]), coverage=0.90)
    return row


def aligned(campaign, hypothesis, experiment, measure):
    """The ART of a number, on its logarithm, with only the rounds in which the four scenarios have one."""
    found = campaign.of(experiment, measure)
    complete = [n for n in campaign.rounds if all(n in found.get(s, {}) for s in "abcd")]
    dropped = [n for n in campaign.rounds if n not in complete]
    points = [(n, int(s in "bd"), int(s in "cd"), math.log(found[s][n]) if found[s][n] > 0 else -math.inf) for n in complete for s in "abcd"]
    note = f"rounds left out, without the four: {', '.join(map(str, dropped))}" if dropped else ""
    result = stats.art(*zip(*points)) if len(complete) > 1 else None
    out = []
    for effect in stats.EFFECTS:
        row = {"hypothesis": hypothesis, "test": "art", "experiment": experiment, "measure": measure, "comparison": effect,
               "what": f"aligned ranks, the round as a block, {len(complete)} rounds", "n": len(complete) * 4, "note": note}
        if result is None:
            row["verdict"] = "can't: a value is infinite" if len(complete) > 1 else f"can't with {len(complete)} round"
        else:
            found_effect = result["effects"][effect]
            worst = max(max(abs(v) for v in result["sums"].values()), max(abs(f) for v in result["others"].values() for f in v.values()))
            row.update(estimate=found_effect["f"], p=found_effect["p"],
                       verdict="differ" if found_effect["p"] < ALPHA else "not shown")
            if worst > 1e-6:
                row["verdict"] = "the alignment doesn't check"
            row["note"] = "; ".join(filter(None, [note, f"F(1, {found_effect['df_error']}); its checks, ~0: {worst:.1e}"]))
        out.append(row)
    return out


def scenarios(campaign):
    """Each number of each hypothesis in each scenario: its median, with the smallest and the largest."""
    out = []
    for hypothesis, _, experiment, numbers in tables.TABLES:
        for measure, what, _, _ in numbers:
            found = campaign.of(experiment, measure)
            for scenario in sorted(found):
                s = stats.spread(found[scenario].values())
                out.append({"hypothesis": hypothesis, "test": "median", "experiment": experiment, "measure": measure, "comparison": name(scenario),
                            "what": what, "n": s["n"], "estimate": s["median"], "low": s["low"], "high": s["high"], "coverage": s["coverage"]})
    return out


def analyse(path):
    """Every test of the campaign in measures.csv: the rows of results.csv."""
    campaign = Campaign(path)
    out = []
    for hypothesis, _, test, comparisons in FAMILIES:
        out += family(campaign, hypothesis, test, comparisons)
        if hypothesis == "H1":
            out += [described(campaign, *c) for c in MESH] + [main_effect(campaign, m) for m in ("p95_ms", "cpu_ms_per_page")]
    for a in ART:
        out += aligned(campaign, *a)
    return campaign, out + scenarios(campaign)


# The report

def limits(campaign):
    """What so many rounds can say, before saying anything."""
    r = len(campaign.rounds)
    smallest, covers = (2 / math.comb(2 * r, r), stats.hodges_lehmann(list(range(r)), list(range(r)))["coverage"]) if r else (1, 0)
    sessions = sorted(set(campaign.sessions.values()))
    text = [f"{r} rounds in {len(sessions)} session{'s' if len(sessions) != 1 else ''}. What so many can say, whatever is measured:", ""]
    text.append(f"- **Whether two scenarios differ** (Mann-Whitney, {r} v {r}): the smallest p there can be is {smallest:.4f}"
                + (", over 5 %: no difference can be shown, however far apart they are." if smallest >= ALPHA else
                   f"; in a family of four, after Holm, {4 * smallest:.4f}."))
    text.append(f"- **How much** (Hodges-Lehmann): the interval of {r} v {r} covers {100 * covers:.1f} % of the times"
                + (": with so few, no interval short of the whole line covers 95 %, and how much is only the estimate." if covers == 1 else "."))
    if r >= 2:
        text.append(f"- **Whether they are the same** (TOST, H1): the 90 % interval of the mean of {r} quotients, with Student's t on {r - 1} "
                    "degree" + ("s" if r > 2 else "") + " of freedom" + (": with so few, it rests entirely on their being normal." if r < 5 else "."))
    text.append(f"- **The same, with no assumption about the shape:** all of them inside the margin has a chance of {0.5 ** r:.3f}"
                + (", over 5 %: it needs five rounds." if 0.5 ** r >= ALPHA else "."))
    text.append(f"- **The median of a scenario,** between its smallest and largest value, {100 * (1 - 2 * 0.5 ** r):.1f} % of the times.")
    text.append(f"- **The ART:** the error of its F has {max(3 * r - 3, 0)} degrees of freedom.")
    return text + [""]


def head(row):
    return f"{WHAT.get(row['measure'], row['measure']).split(',')[0]}, {row['comparison']}: {row['what']}"


def interval_text(row, ratio):
    if row.get("estimate") is None:
        return "–"
    if row["high"] == math.inf and row["low"] == (0 if ratio else -math.inf) and row["coverage"] == 1:
        return f"{shown(row['estimate'], ratio)} (no interval: with so few, it would be every number)"
    return f"{shown(row['estimate'], ratio)} ({shown(row['low'], ratio)} to {shown(row['high'], ratio)}, covers {100 * row['coverage']:.0f} %)"


def probability(value):
    return "–" if value is None else f"{value:.4f}" if value >= 0.0001 else f"{value:.1e}"


def share(value):
    return "–" if value is None else f"{100 * value:.0f} %"


def report(campaign, out, plan):
    text = [f"# The analysis of {plan}", "", *limits(campaign)]
    if campaign.empty:
        text += ["**Empty in measures.csv** (a run that counts, without that number): "
                 + "; ".join(f"{m} of {name(s)} in {e}, {len(n)} runs" for (e, m, s), n in sorted(campaign.empty.items())), ""]
    by = lambda hypothesis, test: [r for r in out if r["hypothesis"] == hypothesis and r["test"] == test]
    for hypothesis, claim, test, comparisons in FAMILIES:
        rows_of = by(hypothesis, test)
        text += [f"## {hypothesis}. {claim}", ""]
        if test == "tost":
            text += ["Decides: two one-sided tests on the quotient of each round, its 90 % interval within 0.90 and 1.10 (ADR 0012), Holm over the four.", ""]
            lines = [[head(r), str(r["n"]), interval_text(r, True), probability(r.get("p")), probability(r.get("p_holm")), r["verdict"], r.get("note", "")]
                     for r in rows_of]
            text += tables.table(["", "rounds", "quotient (90 % interval)", "p", "Holm", "verdict", ""], lines)
            text += ["Next to it, and not deciding: whether they differ at all (Mann-Whitney, not paired) and by how many times.", ""]
            for c in comparisons:
                r = test_difference(campaign, *c)
                if "p" in r:
                    text.append(f"- {head(r)}: × {interval_text(r, True)}, p {probability(r['p'])}")
            text.append("")
            for r in by("H1", "described"):
                text.append(f"- **{head(r)}**, described: × {interval_text(r, True)}, from {r['n']} rounds")
            text.append("")
        else:
            ratio = any(quotient(c[1]) for c in comparisons)
            if test == "interval":
                text += ["No p: how much the security adds, and at most how much (the upper end of the interval).", ""]
                lines = [[head(r), f"{r['n']} v {r['m']}", interval_text(r, quotient(r["measure"])), r["verdict"], r.get("note", "")] for r in rows_of]
                text += tables.table(["", "runs", "how much more (interval)", "verdict", ""], lines)
            else:
                text += [f"Decides: exact Mann-Whitney, Holm over the {len(rows_of)}." if len(rows_of) > 1 else "Decides: exact Mann-Whitney, alone.", ""]
                lines = [[head(r), f"{r['n']} v {r['m']}", ("× " if quotient(r["measure"]) else "") + interval_text(r, quotient(r["measure"])),
                          share(r.get("superiority")), probability(r.get("p")), probability(r.get("p_holm")), r.get("verdict", ""), r.get("note", "")]
                         for r in rows_of]
                text += tables.table(["", "runs", "how much (interval)" if not ratio else "how many times (interval)", "first larger in", "p", "Holm",
                                      "verdict", ""], lines)
            if hypothesis == "H2":
                attempts = campaign.of("e3i", "attempts")
                text += ["Attempts: " + ", ".join(f"{name(s)} {sum(v.values()):.0f}" for s, v in sorted(attempts.items())), ""]
        arts = [r for a in ART if a[0] == hypothesis for r in by(hypothesis, "art") if r["measure"] == a[2]]
        if arts:
            text += ["The two factors and their interaction (ART, the round as a block; described, not corrected):", ""]
            lines = [[r["measure"], r["comparison"], shown(r.get("estimate")), probability(r.get("p")), r["verdict"], r.get("note", "")] for r in arts]
            text += tables.table(["", "effect", "F", "p", "verdict", ""], lines)
    text += ["## Each scenario", "", "The median of each number, and from the smallest to the largest value.", ""]
    for hypothesis, _, experiment, numbers in tables.TABLES:
        for measure, what, _, _ in numbers:
            found = [r for r in out if r["test"] == "median" and (r["hypothesis"], r["experiment"], r["measure"]) == (hypothesis, experiment, measure)]
            if found:
                text.append(f"- {hypothesis}, {what}: " + "; ".join(f"{r['comparison']} {shown(r['estimate'])} ({shown(r['low'])} to {shown(r['high'])}, {r['n']})"
                                                                for r in found))
    return text + [""]


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("measures", help="measures.csv of a campaign (results/<plan>/measures.csv)")
    parser.add_argument("--out", help="where to write (the folder of measures.csv, analysis/)")
    args = parser.parse_args()
    path = pathlib.Path(args.measures).resolve()
    if not path.exists():
        sys.exit(f"{path}: there is no such file")
    where = pathlib.Path(args.out).resolve() if args.out else path.parent / "analysis"
    where.mkdir(parents=True, exist_ok=True)
    campaign, out = analyse(path)
    plan = path.parent.name if path.stem == "measures" else path.stem.removesuffix("-measures")
    text = report(campaign, out, plan)
    (where / "report.md").write_text("\n".join(text))
    write(where / "results.csv", FIELDS, [{k: v for k, v in r.items() if k in FIELDS} for r in out])
    figures.draw(campaign, FAMILIES, WHAT, where)
    print("\n".join(text))
    print(f"In {where}")


if __name__ == "__main__":
    main()
