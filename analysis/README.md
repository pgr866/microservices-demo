# The analysis

*[Español](README.es.md)*

What a campaign says about each hypothesis, from its `measures.csv`, with the tests that were fixed before measuring ([ADR 0032](../docs/adr/0032-the-analysis-of-the-campaign.md) and [0037](../docs/adr/0037-the-analysis-with-scipy.md)). Why each test, and what the pilot says, is in the [note](../docs/notas/analysis.md).

```bash
analysis/run.sh results/pilot/measures.csv      # writes in results/pilot/analysis/
analysis/run.sh check                           # for the CI: the campaigns of data/ still give the same report
```

It leaves `report.md`, with a verdict for each comparison, and a figure for each hypothesis.

| File | What it is |
|---|---|
| [`analysis.py`](analysis.py) | The tests, the report and the figures |
| [`run.sh`](run.sh), [`Dockerfile`](Dockerfile), [`requirements.txt`](requirements.txt) | How it runs: in its own image, with numpy, scipy and matplotlib |
| [`data/pilot/`](data/pilot/report.md) | The pilot and its report |
| [`data/made-up/`](data/made-up/report.md) | A campaign of five rounds, made up so that every verdict comes out |

## The verdicts

| Verdict | What it means |
|---|---|
| **equivalent**, **inconclusive**, **not equivalent** | H1: whether the security costs less than 10 % |
| **differ**, **not shown** | The others: whether two scenarios differ |
| **can't be shown with so few** | With two runs of each, however far apart they are |
