#!/usr/bin/env python3
"""Whether the analysis says what it should, before it says anything of the campaign: the job analysis of the CI.

    docker build --tag analysis analysis
    docker run --rm --user "$(id -u):$(id -g)" -v "$PWD:/repo:ro" analysis                         # every check
    docker run --rm --user "$(id -u):$(id -g)" -v "$PWD:/repo:ro" analysis python3 analysis/check.py known   # one

- reference: its statistics give what R gives (reference/answers.json), on data whose hash R wrote down with them.
- known: campaigns made up with a known answer: a security that costs 3 % comes out equivalent and one of 20 % doesn't,
  a neighbor that doesn't bother isn't shown to, an interaction planted is found, an infinite value ranks last, a run
  that is missing is said, and two rounds can't. Every verdict appears at least once: an analysis that has never
  said no says nothing.
- rates: a thousand made-up campaigns each: how often it finds what isn't there (about 5 %, never over 7 %, with
  rounds that move a lot and the other factor moving everything) and how often H1 shows what is.
- tables: its numbers are those of campaign/tables.py, on the pilot.
- pilot: the analysis of the pilot runs and says what it said when this was written.
- reader: an infinite number and an empty one, as campaign/results.py writes them and the analysis reads them.
- holm: Holm's correction, on p-values whose answer is worked out by hand.

Exit code: 1 if a check fails; each failure says why.
"""
import hashlib
import json
import math
import pathlib
import random
import re
import statistics
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "campaign"))
sys.path.insert(0, str(ROOT / "analysis"))
import analysis  # noqa: E402
import fake  # noqa: E402
import stats  # noqa: E402
import tables  # noqa: E402

HERE = ROOT / "analysis"
PILOT = HERE / "data/pilot-measures.csv"
DRAWS = 1000
CLOSE = 1e-6


def run(spec, **draw):
    """The analysis of a made-up campaign: its rows, by hypothesis, test, number and comparison."""
    with tempfile.TemporaryDirectory() as folder:
        path = fake.save(pathlib.Path(folder) / "measures.csv", fake.draw(spec, **draw))
        campaign, out = analysis.analyse(path)
    found = {(r["hypothesis"], r["test"], r["measure"], r["comparison"]): r for r in out}
    found["campaign"] = campaign
    return found


def expect(wrong, found, key, verdict, why):
    """That the row key says verdict (or starts with it); found[key] may be missing, which is wrong too."""
    got = found.get(key, {}).get("verdict", "nothing")
    if not got.startswith(verdict):
        wrong.append(f"{why}: {' '.join(key)} says «{got}», not «{verdict}»")
    return got


# The checks

def reference():
    """Python against R, on the same data."""
    answers, wrong = json.loads((HERE / "reference/answers.json").read_text()), []
    for name, said in answers["datasets"].items():
        path = HERE / "reference/data" / name
        if hashlib.sha256(path.read_bytes()).hexdigest() != said["sha256"]:
            wrong.append(f"{name}: it isn't the data that R answered for (its sha256)")
            continue
        found = tables.rows(path)
        if name.startswith("mw-"):
            x = [float(r["value"]) for r in found if r["group"] == "x"]
            y = [float(r["value"]) for r in found if r["group"] == "y"]
            mine = {"p": stats.mann_whitney(x, y)["p"]}
            if "estimate" in said["answers"]:
                shift = stats.hodges_lehmann(x, y)
                mine.update(estimate=shift["estimate"], low=shift["low"], high=shift["high"], coverage=shift["coverage"])
        elif name.startswith("art-"):
            columns = [[int(r["round"]) for r in found], [int(r["security"]) for r in found], [int(r["resilience"]) for r in found],
                       [float(r["y"]) for r in found]]
            result = stats.art(*columns)["effects"]
            mine = {f"{k}.{field}": v[field] for k, v in result.items() for field in ("f", "p", "df_error")}
        elif name.startswith("t-"):
            values = [float(r["value"]) for r in found]
            spread, both = stats.interval(values), stats.tost(values, analysis.LOW, analysis.HIGH)
            mine = {"mean": spread["mean"], "low": spread["low"], "high": spread["high"], "tost": both["p"]}
        elif name.startswith("holm"):
            mine = {f"p{i}": v for i, v in enumerate(stats.holm([float(r["p"]) for r in found]))}
        for key, theirs in said["answers"].items():
            ours, theirs = mine.get(key), float(theirs)                 # jsonlite writes infinity as "Inf"
            if ours == theirs:
                continue
            if ours is None or not math.isclose(ours, theirs, rel_tol=CLOSE, abs_tol=CLOSE):
                wrong.append(f"{name}: {key} is {ours} here and {theirs} in R")
    print(f"reference: {len(answers['datasets'])} datasets, {sum(len(s['answers']) for s in answers['datasets'].values())} numbers, "
          f"against R {answers['r']} with ARTool {answers['ARTool']} and coin {answers['coin']}")
    return wrong


def known():
    """Made-up campaigns whose answer is known."""
    wrong, verdicts = [], set()
    seen = lambda found: verdicts.update(re.split(r" with |:| [0-9]", r.get("verdict", ""))[0] for k, r in found.items() if k != "campaign")
    h1 = lambda measure, pair: ("H1", "tost", measure, pair)

    base = run(fake.PILOT, seed=1)
    seen(base)
    for measure in ("p95_ms", "cpu_ms_per_page"):
        for pair in ("B / A", "D / C"):
            expect(wrong, base, h1(measure, pair), "equivalent", "a security that costs 3 % or less")
    for pair in ("C − A", "D − B"):
        expect(wrong, base, ("H4a", "mann-whitney", "served_again_s", pair), "differ", "the user served at once with two replicas")
        if base.get(("H4a", "mann-whitney", "served_again_s", pair), {}).get("p") != 2 / 252:
            wrong.append(f"H4a {pair}: five against five all apart is p = 2/252, not {base.get(('H4a', 'mann-whitney', 'served_again_s', pair), {}).get('p')}")
    expect(wrong, base, ("H2", "mann-whitney", "got_in", "B − A"), "differ", "an intruder that gets in in A and never in B")
    expect(wrong, base, ("H4c", "mann-whitney", "failed_while_on", "C − C′"), "differ", "a circuit breaker that saves purchases")
    expect(wrong, base, ("H4b", "interval", "kyverno_ms", "B − A"), "at most", "Kyverno's time, how much at most")

    dear = run(fake.pilot(**{"e1:p95_ms": {"b": 37.3 * 1.20, "d": 36.8 * 1.20}}), seed=2)
    seen(dear)
    for pair in ("B / A", "D / C"):
        expect(wrong, dear, h1("p95_ms", pair), "not equivalent", "a security that costs 20 %")
        different = analysis.test_difference(dear["campaign"], "e1", "p95_ms", pair[0].lower(), pair[-1].lower(), "")
        if not different["p"] < stats.ALPHA:
            wrong.append(f"a security that costs 20 %: Mann-Whitney of {pair} gives p {different['p']:.4f}, not under 5 %")
    expect(wrong, dear, ("H1", "art", "p95_ms", "security"), "differ", "a security that costs 20 %, in the ART")

    noisy = fake.pilot()
    noisy["e1", "p95_ms"] = fake.number(noisy["e1", "p95_ms"]["centres"], 0.031, 0.15)
    loose = run(noisy, seed=3)
    seen(loose)
    expect(wrong, loose, h1("p95_ms", "B / A"), "inconclusive", "a security that costs 3 %, measured with a spread of 15 %")

    quiet = run(fake.pilot(**{"e3n:times_slower_p95": {"a": 1.0, "b": 1.0, "c": 1.0, "d": 1.0}}), seed=4)
    seen(quiet)
    for pair in ("B / A", "D / C"):
        expect(wrong, quiet, ("H3", "mann-whitney", "times_slower_p95", pair), "not shown", "a neighbor that doesn't bother")
    expect(wrong, quiet, ("H3", "art", "times_slower_p95", "security"), "not shown", "a neighbor that doesn't bother, in the ART")

    crossed = run(fake.pilot(**{"e1:p95_ms": {"b": 37.3, "c": 37.3, "d": 37.3 * 1.20, "a": 37.3}}), seed=5)
    seen(crossed)
    expect(wrong, crossed, ("H1", "art", "p95_ms", "security:resilience"), "differ", "an interaction planted: only D is slower")
    calm = run(fake.pilot(**{"e1:p95_ms": {"b": 37.3, "c": 37.3, "d": 37.3, "a": 37.3}}), seed=5)
    expect(wrong, calm, ("H1", "art", "p95_ms", "security:resilience"), "not shown", "no interaction planted")

    never = run(fake.PILOT, seed=1, fixed=[("e2", "served_again_s", "a", 2, math.inf), ("e3n", "times_slower_p95", "a", 1, math.inf)])
    seen(never)
    row = never.get(("H4a", "mann-whitney", "served_again_s", "C − A"), {})
    if row.get("p") != 2 / 252 or row.get("superiority") != 0 or row.get("low") != -math.inf:
        wrong.append(f"an A that never served again ranks last: p {row.get('p')}, C larger in {row.get('superiority')}, from {row.get('low')}")
    expect(wrong, never, ("H3", "art", "times_slower_p95", "security"), "can't: a value is infinite", "an infinite value in the ART")
    expect(wrong, never, ("H3", "mann-whitney", "times_slower_p95", "B / A"), "differ", "an infinite value in A, in Mann-Whitney")

    short = run(fake.PILOT, seed=6, missing=[("e3n", "b", 3)])
    seen(short)
    row = short.get(("H3", "mann-whitney", "times_slower_p95", "B / A"), {})
    if (row.get("n"), row.get("m")) != (4, 5) or "B, no run in round 3" not in row.get("note", "") or row.get("p") != 2 / 126:
        wrong.append(f"a run that is missing: {row.get('n')} v {row.get('m')}, «{row.get('note')}», p {row.get('p')}")
    art = short.get(("H3", "art", "times_slower_p95", "security"), {})
    if "rounds left out, without the four: 3" not in art.get("note", ""):
        wrong.append(f"a run that is missing, in the ART: «{art.get('note')}»")

    two = run(fake.PILOT, rounds=2, sessions=(2,), seed=7)
    seen(two)
    for key in [("H2", "mann-whitney", "got_in", "B − A"), ("H4a", "mann-whitney", "served_again_s", "C − A"), ("H4c", "mann-whitney", "failed_while_on", "C − C′")]:
        expect(wrong, two, key, "can't with 2 v 2", "two rounds")
    # Where R can't answer (coin, with every value the same): nothing apart, p = 1.
    if stats.mann_whitney([0] * 5, [0] * 5)["p"] != 1:
        wrong.append("two groups with every value the same don't give p = 1")
    missing = {"differ", "not shown", "equivalent", "inconclusive", "not equivalent", "can't"} - verdicts
    if missing:
        wrong.append(f"verdicts that never came out: {', '.join(sorted(missing))}")
    print(f"known: 9 made-up campaigns; verdicts seen: {', '.join(sorted(v for v in verdicts if v))}")
    return wrong


def rates():
    """How often each test finds what isn't there, and how often H1 shows what is: a thousand campaigns each."""
    chance, wrong, lines = random.Random(2026), [], []

    def campaign(costs, rounds_sd, noise_sd, other=1.0, rounds=5):
        """A, B, C and D of a number on its logarithm: costs of the security in B and D, other the resilience's."""
        out = []
        for r in range(1, rounds + 1):
            move = chance.gauss(0, rounds_sd)
            for s, (security, resilience) in {"a": (0, 0), "b": (1, 0), "c": (0, 1), "d": (1, 1)}.items():
                centre = math.log(costs.get(s, 1.0)) + resilience * math.log(other)
                out.append((r, security, resilience, centre + move + chance.gauss(0, noise_sd)))
        return out

    def share(test, draws=DRAWS):
        return sum(test() for _ in range(draws)) / draws

    def whitney(rounds_sd, other, cost=1.0):
        points = campaign({"b": cost}, rounds_sd, 0.012, other)
        return stats.mann_whitney([y for _, s, r, y in points if (s, r) == (1, 0)], [y for _, s, r, y in points if (s, r) == (0, 0)])["p"] < stats.ALPHA

    def aligned(effect, rounds_sd, other):
        result = stats.art(*zip(*campaign({}, rounds_sd, 0.012, other)))
        return result["effects"][effect]["p"] < stats.ALPHA

    def tost(cost):
        by = {(r, s, e): y for r, s, e, y in campaign({"b": cost}, 0.031, 0.012)}
        logs = [by[r, 1, 0] - by[r, 0, 0] for r in range(1, 6)]               # B / A of each round
        return stats.tost(logs, analysis.LOW, analysis.HIGH)["p"] < stats.ALPHA

    # Without rounds, about 3 %: with five against five, the p just under 5 % is 8/252. With rounds that move both
    # alike, fewer: Mann-Whitney ignores the round, which costs it power and never makes it find what isn't there.
    found = share(lambda: whitney(0.0, 1.0))
    lines.append(f"  Mann-Whitney, nothing there, no rounds: {100 * found:.1f} % of the times (between 1 and 7 %)")
    if not 0.01 <= found <= 0.07:
        wrong.append(f"Mann-Whitney, nothing there, no rounds: {100 * found:.1f} % of the campaigns, not between 1 and 7 %")
    found = share(lambda: whitney(0.031, 1.0, 1.05))
    lines.append(f"  Mann-Whitney, 5 % apart, rounds 3 %: it differs {100 * found:.1f} % of the times (told, not checked: the price of not pairing)")
    for label, test, top in [
        ("Mann-Whitney, nothing there, rounds 3 %", lambda: whitney(0.031, 1.0), 0.07),
        ("Mann-Whitney, nothing there, rounds 10 %", lambda: whitney(0.10, 1.0), 0.07),
        ("ART, security, nothing there, the resilience ×2, rounds 10 %", lambda: aligned("security", 0.10, 2.0), 0.07),
        ("ART, interaction, nothing there, the resilience ×2, rounds 10 %", lambda: aligned("security:resilience", 0.10, 2.0), 0.07),
        ("ART, security, nothing there, rounds 3 %", lambda: aligned("security", 0.031, 1.0), 0.07),
        ("TOST, a security that costs 10 %, the margin", lambda: tost(1.10), 0.07),
        ("TOST, a security that costs 20 %", lambda: tost(1.20), 0.01),
    ]:
        found = share(test)
        lines.append(f"  {label}: {100 * found:.1f} % of the times (at most {100 * top:.0f} %)")
        if found > top:
            wrong.append(f"{label}: {100 * found:.1f} % of the campaigns, over {100 * top:.0f} %")
    found = share(lambda: tost(1.03))
    lines.append(f"  TOST, a security that costs 3 %: equivalent {100 * found:.1f} % of the times (at least 80 %)")
    if found < 0.80:
        wrong.append(f"TOST, a security that costs 3 %: equivalent only {100 * found:.1f} % of the times")
    print(f"rates: {DRAWS} campaigns of five rounds for each\n" + "\n".join(lines))
    return wrong


def tables_same():
    """The numbers of the analysis, against those of campaign/tables.py, on the pilot."""
    wrong = []
    data = tables.Measures(PILOT)
    _, rows = tables.hypotheses(data)
    campaign, out = analysis.analyse(PILOT)
    medians = {(r["hypothesis"], r["measure"], r["comparison"]): r["estimate"] for r in out if r["test"] == "median"}
    theirs = {}
    for r in rows:
        theirs.setdefault((r["hypothesis"], r["measure"], r["what"]), []).append(float(r["value"]))
    compared = 0
    for (hypothesis, measure, label), values in theirs.items():
        if (hypothesis, measure, label) in medians:
            compared += 1
            if not math.isclose(statistics.median(values), medians[hypothesis, measure, label], rel_tol=1e-3, abs_tol=1e-4):
                wrong.append(f"{hypothesis} {measure} {label}: median {medians[hypothesis, measure, label]} here, and of {values} in tables.py")
    for r in out:
        if r["test"] != "tost" or r.get("estimate") is None:
            continue
        label = next((k for k in theirs if k[0] == "H1" and k[1] == r["measure"] and k[2].startswith(r["comparison"] + ":")), None)
        if label is None:
            wrong.append(f"H1 {r['measure']} {r['comparison']}: tables.py doesn't have it")
            continue
        compared += 1
        mean = math.exp(sum(math.log(v) for v in theirs[label]) / len(theirs[label]))
        if not math.isclose(mean, r["estimate"], rel_tol=1e-3):
            wrong.append(f"H1 {r['measure']} {r['comparison']}: {r['estimate']:.4f} here and {mean:.4f} from the quotients of tables.py")
    if compared < 40:
        wrong.append(f"only {compared} numbers compared with tables.py")
    print(f"tables: {compared} numbers of the pilot, the same in tables.py")
    return wrong


def pilot():
    """The analysis of the pilot, which has to say what it said when this was written."""
    wrong = []
    with tempfile.TemporaryDirectory() as folder:
        where = pathlib.Path(folder)
        campaign, out = analysis.analyse(PILOT)
        text = analysis.report(campaign, out, "pilot")
        analysis.write(where / "results.csv", analysis.FIELDS, [{k: v for k, v in r.items() if k in analysis.FIELDS} for r in out])
        drawn = analysis.figures.draw(campaign, analysis.FAMILIES, analysis.WHAT, where)
        if drawn != ["H1", "H2", "H3", "H4a", "H4b", "H4c"]:
            wrong.append(f"figures drawn: {drawn}")
    found = {(r["hypothesis"], r["test"], r["measure"], r["comparison"]): r for r in out}
    for (measure, pair), (low, high, verdict) in {("p95_ms", "B / A"): (0.965, 1.091, "inconclusive"), ("p95_ms", "D / C"): (0.968, 1.151, "inconclusive"),
                                                  ("cpu_ms_per_page", "B / A"): (0.964, 0.997, "equivalent"),
                                                  ("cpu_ms_per_page", "D / C"): (0.955, 0.975, "equivalent")}.items():
        row = found.get(("H1", "tost", measure, pair), {})
        if (round(row.get("low", 0), 3), round(row.get("high", 0), 3), row.get("verdict")) != (low, high, verdict):
            wrong.append(f"the pilot, H1 {measure} {pair}: {row.get('low')} to {row.get('high')}, {row.get('verdict')}; it was {low} to {high}, {verdict}")
    for key in [k for k in found if k[1] == "mann-whitney"]:
        expect(wrong, found, key, "can't with 2 v 2", "the pilot, two rounds")
    expect(wrong, found, ("H4b", "interval", "kyverno_ms", "B − A"), "no numbers", "the pilot, which is older than Kyverno's time")
    if not any("2 rounds in 1 session" in line for line in text):
        wrong.append("the report of the pilot doesn't say how many rounds")
    print(f"pilot: {len(out)} rows, {len(text)} lines of report")
    return wrong


def reader():
    """What campaign/results.py writes of a number worse than any that could be measured (infinite) and of one that is
    missing (empty), and that the analysis reads both for what they are."""
    import results
    wrong = []
    if results.worst(None, True) != math.inf or results.worst(None, False) is not None or results.worst(2.5, True) != 2.5:
        wrong.append("results.py: a censored number isn't infinite, or a missing one isn't empty, or a number isn't itself")
    before, during = {"p95_ms": 40.0}, {"p95_ms": None}
    if not results.too_many_failed(before, during, "p95_ms") or results.too_many_failed({"p95_ms": None}, during, "p95_ms"):
        wrong.append("results.py: too many failed isn't a percentile before and none while it was on")
    drawn = fake.draw(fake.PILOT, seed=1)
    for r in drawn:
        if (r["experiment"], r["measure"], r["scenario"], r["round"]) == ("e2", "served_again_s", "a", 2):
            r["value"] = math.inf
        if (r["experiment"], r["measure"], r["scenario"], r["round"]) == ("e2", "kyverno_ms", "b", 3):
            r["value"] = ""
    with tempfile.TemporaryDirectory() as folder:
        campaign = analysis.Campaign(fake.save(pathlib.Path(folder) / "measures.csv", drawn))
    if campaign.of("e2", "served_again_s")["a"].get(2) != math.inf:
        wrong.append("an infinite value in measures.csv isn't read as infinite")
    if 3 in campaign.of("e2", "kyverno_ms")["b"] or campaign.empty.get(("e2", "kyverno_ms", "b")) != {3}:
        wrong.append("an empty value in measures.csv is read as a number, or isn't said to be empty")
    print("reader: infinite and empty, written by results.py and read by the analysis")
    return wrong


def holm():
    """Holm's correction, worked out by hand: 0.005 × 4, 0.01 × 3, 0.03 × 2 and then never less than that, 0.04 × 1."""
    found, wrong = stats.holm([0.01, 0.04, 0.03, 0.005, None]), []
    if [None if v is None else round(v, 12) for v in found] != [0.03, 0.06, 0.06, 0.02, None]:
        wrong.append(f"Holm of 0.01, 0.04, 0.03 and 0.005 gives {found}, not 0.03, 0.06, 0.06 and 0.02")
    if stats.holm([0.5, 0.6]) != [1.0, 1.0] or stats.holm([]) != []:
        wrong.append("Holm doesn't stop at 1, or fails with nothing")
    print("holm: two families worked out by hand")
    return wrong


CHECKS = {"reference": reference, "known": known, "rates": rates, "tables": tables_same, "pilot": pilot, "reader": reader, "holm": holm}


def main():
    names = sys.argv[1:] or list(CHECKS)
    unknown = [n for n in names if n not in CHECKS]
    if unknown:
        sys.exit(f"no check called {', '.join(unknown)}: {', '.join(CHECKS)}")
    failed = []
    for name in names:
        wrong = CHECKS[name]()
        for w in wrong:
            print(f"  NO: {w}")
        if wrong:
            failed.append(name)
    print(f"\n{len(names) - len(failed)} of {len(names)} checks pass" + (f"; they don't: {', '.join(failed)}" if failed else ""))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
