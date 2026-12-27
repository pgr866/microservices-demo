# The analysis

What a campaign says about each hypothesis, from its `measures.csv`, with the tests that were fixed before measuring ([ADR 0032](../docs/adr/0032-the-analysis-of-the-campaign.md)). Why each test, and what the pilot says, is in the [note](../docs/notas/analysis.md).

```bash
analysis/run.sh results/pilot/measures.csv      # writes in results/pilot/analysis/
analysis/run.sh check                           # whether the analysis is right: the job of the CI, ~30 s
```

It leaves:

- **`report.md`:** what so many rounds can say, and then each hypothesis: its comparisons, how much, p and the verdict.
- **`results.csv`:** the same, a row for each test.
- **`<hypothesis>.svg`:** the value of each scenario in each round.

| File | What it does |
|---|---|
| [`analysis.py`](analysis.py) | The tests of each hypothesis, the verdicts and the report |
| [`hypotheses.py`](hypotheses.py) | What each hypothesis compares, and how `measures.csv` is read |
| [`stats.py`](stats.py) | The statistics, each one written out |
| [`figures.py`](figures.py) | The figures |
| [`check.py`](check.py), [`fake.py`](fake.py) | The checks of the CI, with made-up campaigns whose answer is known |
| [`data/pilot-measures.csv`](data/pilot-measures.csv) | The pilot, since `results/` isn't in git |
| [`reference/`](reference) | What R says of the same data |

## The verdicts

| Verdict | What it means |
|---|---|
| **equivalent**, **inconclusive**, **not equivalent** | H1: whether the security costs less than 10 % |
| **differ**, **not shown** | The others: whether two scenarios differ |
| **can't with 2 v 2** | So few rounds can't show it, however far apart they are |
| **at most** | H4b: how much the security adds, at most |
| **described** | It decides nothing |

## R as the referee

R does the same tests, by other hands, on the 18 files of `reference/data/`, and its answers are in git. The CI compares with them. It runs by hand, only if a file of data changes:

```bash
docker build --tag reference analysis/reference && docker run --rm --user "$(id -u):$(id -g)" -v "$PWD:/repo" reference
```

The libraries are in `requirements.in`; `uv pip compile --generate-hashes requirements.in -o requirements.txt` writes their hashes.
