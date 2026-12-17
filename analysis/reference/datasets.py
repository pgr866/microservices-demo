#!/usr/bin/env python3
"""The data that R answers for (reference.R): small, written always the same, and kept in git with R's answers.

    docker run --rm --user "$(id -u):$(id -g)" -v "$PWD:/repo" analysis python3 analysis/reference/datasets.py

mw-*: two groups, x and y, for Mann-Whitney (and, with no ties, Hodges-Lehmann); art-*: the four scenarios of each
round, for the ART; t-*: logarithms of quotients, for the interval and TOST of H1; holm: p-values. Some come from
the pilot (analysis/data), others from fake.py, and the rest are written here, each one for a case that can go wrong.
"""
import csv
import math
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "campaign"))
sys.path.insert(0, str(ROOT / "analysis"))
import fake  # noqa: E402
import tables  # noqa: E402

OUT = ROOT / "analysis/reference/data"


def save(name, fields, lines):
    with (OUT / name).open("w", newline="") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(fields)
        out.writerows(lines)


def groups(name, x, y):
    save(name, ["group", "value"], [("x", v) for v in x] + [("y", v) for v in y])


def logs(found, scenario):
    return {n: round(math.log(v), 6) for n, v in found[scenario].items()}


def four(name, found):
    """The ART data of a number: its logarithm in the four scenarios of every round that has them."""
    lines = []
    for n in sorted(found["a"]):
        for s, (security, resilience) in {"a": (0, 0), "b": (1, 0), "c": (0, 1), "d": (1, 1)}.items():
            lines.append((n, security, resilience, round(math.log(found[s][n]), 6)))
    save(name, ["round", "security", "resilience", "y"], lines)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    pilot = tables.Measures(ROOT / "analysis/data/pilot-measures.csv")
    groups("mw-apart.csv", [3.3, 4.0, 3.6, 3.9, 3.1], [0.4, 0.9, 1.2, 0.2, 0.7])
    groups("mw-overlap.csv", [37.1, 38.4, 36.2, 39.9, 37.6], [36.9, 38.1, 35.8, 36.6, 38.8])
    groups("mw-short.csv", [7.92, 8.31, 6.48, 7.75], [1.02, 1.05, 0.98, 1.11, 1.04])
    groups("mw-two.csv", [3.3, 4.0], [3.8, 4.1])
    groups("mw-ties.csv", [3, 3, 4, 5, 3], [4, 5, 5, 4.5, 6])
    groups("mw-zeros.csv", [0, 0, 0, 0, 0], [3.3, 4.0, 3.6, 3.9, 3.1])
    groups("mw-inf.csv", [0, 0, 0.4, 0, 0], [3.3, math.inf, 3.6, 3.9, 3.1])
    for measure, short in (("p95_ms", "p95"), ("cpu_ms_per_page", "cpu")):
        four(f"art-pilot-{short}.csv", pilot.of("e1", measure))
    four("art-pilot-slower.csv", pilot.of("e3n", "times_slower_p95"))
    for name, change in (("crossed", {"d": 37.3 * 1.2}), ("null", {"c": 37.3 * 2, "d": 37.3 * 2})):
        spec = fake.pilot(**{"e1:p95_ms": {"a": 37.3, "b": 37.3, "c": 37.3, "d": 37.3, **change}})
        drawn = [r for r in fake.draw(spec, seed=11) if r["measure"] == "p95_ms"]
        found = {}
        for r in drawn:
            found.setdefault(r["scenario"], {})[r["round"]] = r["value"]
        four(f"art-{name}.csv", found)
    for pair in (("b", "a"), ("d", "c")):
        quotients = tables.compare(pilot.of("e1", "p95_ms"), *pair, "quotient")
        save(f"t-pilot-{''.join(pair)}.csv", ["value"], [(round(math.log(v), 6),) for v in quotients.values()])
    save("t-five.csv", ["value"], [(v,) for v in (0.0312, 0.0198, 0.0405, 0.0251, 0.0287)])
    save("t-wide.csv", ["value"], [(v,) for v in (0.1702, -0.0911, 0.0598, 0.2133, -0.0274)])
    # Near the lower end of the margin, where 0.90 and 1 / 1.10 are not the same thing.
    save("t-lower.csv", ["value"], [(v,) for v in (-0.0712, -0.0895, -0.0634, -0.0811, -0.0757)])
    save("holm.csv", ["p"], [(v,) for v in (0.01, 0.04, 0.03, 0.005, 0.2)])
    print(f"In {OUT}: {len(list(OUT.glob('*.csv')))} datasets")


if __name__ == "__main__":
    main()
