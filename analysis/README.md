# The analysis

What a campaign says about each hypothesis, from its `measures.csv`, with the tests fixed before measuring it ([ADR 0032](../docs/adr/0032-the-analysis-of-the-campaign.md)). Why each test and what the pilot says, in the [note](../docs/notas/analysis.md).

## Running it

It runs in its own image, Python with numpy, scipy and matplotlib by their hashes (`requirements.txt`, written by `uv pip compile --generate-hashes requirements.in -o requirements.txt`). The code isn't in the image: it comes from the repository, so the image is only built again when the libraries change. It isn't one of the images that the CD builds.

```bash
analysis/run.sh results/pilot/measures.csv
```

```bash
analysis/run.sh check
```

The first writes in `results/pilot/analysis/`; the second runs the checks of the CI, and `analysis/run.sh check known` only one.

- **`report.md`:** what so many rounds can say, whatever is measured; for each hypothesis its comparisons, how much with its interval and how much that interval really covers, p, p after Holm and the verdict; the ART of the latency, the CPU and the noisy neighbor; and each number of each scenario, its median between its smallest and largest value.
- **`results.csv`:** the same, a row for each test, unrounded.
- **`<hypothesis>.svg`:** the value of each scenario in each round, and its median; for H1, also the quotient of each round with the margin.

The verdicts: **differ**, **not shown** and **can't with n v m** for whether two scenarios differ; **equivalent**, **inconclusive** and **not equivalent** for H1; **at most** for H4b; **described** for what decides nothing.

## The pieces

| File | What it does |
|---|---|
| `analysis.py` | Reads `measures.csv` as [`campaign/tables.py`](../campaign/tables.py) does, with its comparisons; the families of each hypothesis, Holm within each one, the verdicts and the report |
| `stats.py` | The statistics, each one written out: ranks, exact Mann-Whitney with ties, Hodges-Lehmann, the t interval and TOST, the check of H1 with no shape, Holm and the ART |
| `figures.py` | The figures, static SVG |
| `fake.py` | Campaigns made up with a known answer, with the spreads of the pilot |
| `check.py` | The checks of the CI (below) |
| `data/pilot-measures.csv` | The pilot, as today's [`campaign/results.py`](../campaign/results.py) reads it: `results/` isn't in git |
| `reference/` | R as the referee (below) |

`measures.csv` writes `inf` for a number worse than any that could be measured (the user never served again within the run, or no p95 because too many pages failed) and leaves empty one that is missing. Infinity ranks last and ties with another; the ART can't take it and says so. An empty one is a run without that number, and the report says which.

## The checks

`check.py`, the job `analysis` of the CI, which `ci` waits for, in ~30 s:

- **`reference`:** what `stats.py` gives on the datasets of `reference/data/` is what R gave, to a millionth, and they are the data R answered for, by their hash.
- **`known`:** made-up campaigns whose answer is known. A security that costs 3 % comes out equivalent, one of 20 % not equivalent and different, one of 3 % measured with a spread of 15 % inconclusive; a neighbor that doesn't bother isn't shown to; an interaction planted is found, and none if none is; an infinite value ranks last; a missing run is said, and the ART leaves its round out; two rounds can't. Each verdict has to come out at least once.
- **`rates`:** a thousand campaigns each: how often Mann-Whitney and the ART find what isn't there (never over 7 %, with rounds that move up to 10 % and the other factor doubling everything), and how often TOST shows a cost of 3 % (at least 80 %), 10 % (at most 7 %) and 20 % (at most 1 %) to be within the margin.
- **`tables`:** the medians and quotients of the pilot are those of `campaign/tables.py`.
- **`pilot`:** the analysis of the pilot says what it said when it was written.
- **`reader`:** `campaign/results.py` writes infinity and empty as it should, and the analysis reads them as such.
- **`holm`:** two families worked out by hand.

## The referee

R does the same tests, by other hands: ARTool is where the aligned ranks come from, and coin counts the exact Mann-Whitney with ties. It runs by hand, never in the CI, which only reads its answers.

```bash
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD:/repo" analysis python3 analysis/reference/datasets.py
```

```bash
docker build --tag reference analysis/reference && docker run --rm --user "$(id -u):$(id -g)" -v "$PWD:/repo" reference
```

The first writes the datasets, always the same; the second, `reference/answers.json`, with R's version, those of its packages and the sha256 of each dataset. Both go to git. The image is R 4.6.2 by its digest, with the packages as they were on one day (a dated copy of CRAN).
