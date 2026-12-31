# The analysis

*[Español](README.es.md)*

What a campaign says about each hypothesis, from its `measures.csv`, with the tests that were fixed before measuring ([ADR 0032](../docs/adr/0032-the-analysis-of-the-campaign.md) and [0037](../docs/adr/0037-the-analysis-with-scipy.md)).

| File | What it is |
|---|---|
| [`analysis.py`](analysis.py) | The tests, the report and the figures |
| [`run.sh`](run.sh), [`Dockerfile`](Dockerfile), [`requirements.txt`](requirements.txt) | How it runs: in its own image, with numpy, scipy and matplotlib |
| [`data/pilot/`](data/pilot/report.md) | The pilot and its report |
| [`data/made-up/`](data/made-up/report.md) | A campaign of five rounds, made up so that every verdict comes out |

## Run it

```sh
analysis/run.sh results/pilot/measures.csv      # writes in results/pilot/analysis/
analysis/run.sh check                           # for the CI: the campaigns of data/ still give the same report
```

It leaves `report.md`, with a verdict for each comparison, and a figure for each hypothesis. To see what it is like without running anything, the [report of the pilot](data/pilot/report.md). In the campaign it runs at the end of each round, with what there is until then.

## Where the data come from

Each run leaves its folder, with what k6, the fault and Prometheus wrote down. [`campaign/results.py`](../campaign/results.py) works out each number from them (p95, MTTR, CPU per page…) and writes `measures.csv` again: a row per value, with its scenario, its round and its session. `analysis.py` reads it and, for each hypothesis:

1. works out its **comparisons**: B / A and D / C for the security, C / A and D / B for the resilience, and C / C′ for the circuit breaker;
2. **corrects** the p-values, if there are several;
3. gives each one a **verdict**.

**Infinite isn't empty:** if the witness isn't served again before the end, its MTTR is infinite, the worst possible value. Empty is only what wasn't measured.

## The tests

**A statistical test** is a calculation that tells whether the difference between two scenarios comes from the scenario or from chance. It assumes the opposite of what is to be shown, the **null hypothesis** (that they are the same), and works out how rare the data would then be: the **p-value**. If it is under 5 %, it rejects it.

| Test | Where | What it asks |
|---|---|---|
| **TOST** | H1 | Whether two scenarios are **practically the same**: whether they differ by less than 10 % |
| **Mann-Whitney** | H2, H3, H4a, H4c | Whether two scenarios **differ** |
| **Holm** | When a hypothesis has several comparisons | It isn't a test: it corrects the p-values |

- **TOST.** It is needed because seeing no difference doesn't show that the security costs little: there may be too few runs to see it. With the five ratios B / A, one per round, it checks that their interval fits whole between 0.90 and 1.10.
- **Mann-Whitney.** It puts in order the 5 runs of one scenario and the 5 of the other, without looking at how much they are worth, so an odd one doesn't move it. If the two were the same, the probability that the 5 of one all fell on one side would be 0.8 % (2 of the 252 ways of splitting 10 values into two groups).
- **Holm.** The more comparisons, the easier it is that one comes out by chance. With the 4 of H4a, the probability of seeing a difference that doesn't exist would be 12 % without Holm, and 3 % with it.
- **H4b has no test:** it is only described.
- **The round is the block.** It measures the four scenarios within minutes of each other, so what changes with the hours affects them the same.
- **How much they differ** isn't said by p: it is said by the median of each scenario, and its lowest and highest value.
- **Whether the two factors mix** (whether the security costs the same with resilience as without it) is described with the ratios of each round. It is something to comment on, not a hypothesis.

## The verdicts

| Verdict | What it means |
|---|---|
| **equivalent**, **inconclusive**, **not equivalent** | H1: whether the security costs less than 10 % |
| **differ**, **not shown** | The others: whether two scenarios differ |
| **can't be shown with so few** | With two runs of each, however far apart they are |

**What the pilot says, with two rounds** (it only validates the method): the CPU per page is equivalent in the two pairs (B / A 0.98 and D / C 0.965). The p95 is inconclusive: B / A gives 1.03 and D / C 1.06, but its interval reaches 1.15. In the others, the scenarios come out clearly different, but with two rounds that happens by chance 33 % of the time.

Why each test, with a small example, in the [note](../docs/notes/analysis.md).
