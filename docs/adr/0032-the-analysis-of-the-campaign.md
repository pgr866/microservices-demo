# 0032. The analysis of the campaign: a test for each question, fixed before measuring

- Status: Accepted; how much two scenarios differ, H4b, the two factors and who does the sums, replaced by [0037](0037-the-analysis-with-scipy.md)
- Date: 2026-12-17

## Context

What is measured, its numbers and what is compared with what were fixed before ([0002](0002-metric-time-to-ready.md), [0005](0005-metric-time-to-served-again.md), [0007](0007-cost-of-a-gray-failure.md), [0010](0010-cost-of-a-noisy-neighbor.md), [0011](0011-order-and-repetition-of-the-runs.md), [0012](0012-what-e1-compares.md), [0022](0022-the-time-of-the-admission.md), [0025](0025-the-scenarios-run-the-images-of-the-registry.md)): five rounds in two sessions, three and two, and each comparison within a round. What was still open is which test answers each question, how a number that couldn't be measured counts, and what five rounds can say at all. It is fixed here, before the campaign, so that no test is chosen for what it gives. The pilot ([note](../notas/pilot.md)), two rounds in one session, is the data to try it on.

What weighs:

- **Five values a scenario.** An exact rank test of five against five can give at best p = 2/252 = 0.008; three against three, 0.1; two against two, 1/3. Paired by round, five pairs give at best 2/32 = 0.0625: a paired rank test can never show anything with five rounds.
- **H1 has to show that two scenarios are the same;** the others, that they differ. Not seeing a difference isn't showing that there is none.
- **Some numbers are worse than any that can be measured:** the witness wasn't served again before the run ended, or so many pages failed while the neighbor was on that there is no p95. measures.csv left them empty, like a number that is missing, and the analysis would have dropped the worst run of a scenario, which then looks better.
- **The pilot is older than [0022](0022-the-time-of-the-admission.md):** it has no time of Kyverno.
- AGENTS.md said «the session as a block» and «a notebook».

## Decision

**A number worse than any that could be measured is infinite in measures.csv; empty is only one that is missing.** Infinity ranks last, ties with another (two runs that never served again are a tie, a difference of 0), and leaves an interval open at that end. The ART can't take it, since the mean of its cell would be infinite, and says so. Nothing that is measured changes: measures.csv is written again from the files of each run.

**The block is the round, not the session.** A round has the four scenarios a few minutes apart, and a session is made of rounds: the round takes away what the session would, and also what changes within a session (in the pilot, a third more CPU for each page from the afternoon to the night). Only rounds with the four scenarios go into the ART, and it says which it left out.

**H1, whether they are the same: paired, by round.** The logarithm of B / A and of D / C in each round, for the p95 and the CPU for each page ([0012](0012-what-e1-compares.md)). Two one-sided tests (TOST): the 90 % interval of their mean, with Student's t, within log 0.90 and log 1.10, the margin of 0012. Holm over the four. **Equivalent** if, after Holm, p < 0.05; **not equivalent** if the whole interval is beyond one end; **inconclusive** otherwise, which isn't equivalence. Next to it, the same question with no assumption of shape: all the quotients inside the margin, with p = 0.5ⁿ, which needs five rounds; if the two say different things, it is said. Next to it, and not deciding, whether they differ at all (Mann-Whitney) and by how many times. The security as one thing, the mean of the two quotients of each round, and the mesh, A / A0, are described with their interval.

**H2, H3, H4a and H4c, whether they differ: exact Mann-Whitney, not paired, two-sided,** ties with their shared rank and every way of sharing the values out (as R's coin). Paired, nothing could be shown with five rounds; not paired, a round that moves both scenarios alike makes the test find less, never more (a thousand made-up campaigns: 3.6 % false positives with no rounds, 0.1 % with rounds that move 3 %; and a difference of 5 % found 40 % of the times). The differences that these four look for are large: all or nothing in H2, eight times in H3, seconds against none in H4a. A family for Holm is a hypothesis:

| | number | comparisons |
|---|---|---|
| H2 | `got_in`, with the attempts next to it | B − A, D − C |
| H3 | `times_slower_p95` | B / A, D / C |
| H4a | `served_again_s` and `pod_ready_s` | C − A, D − B, each |
| H4c | `failed_while_on` | C − C′, alone |

**Differ** if, after Holm, p < 0.05; **not shown** otherwise; **can't with n v m** if no result could get there, as with two rounds.

**H4b, with no p:** how much the security adds and at most how much, the shift and the upper end of its interval, B − A and D − C of `kyverno_ms` and of `served_again_s`.

**How much, always.** The shift of Hodges-Lehmann, the median of the 25 differences between the runs of two scenarios, with its exact interval as R 4.6 computes it, and how much it really covers: 96.8 % with five against five; with two against two, no interval short of every number covers 95 %, and it is said. The share of pairs in which the first is larger. For a quotient, on the logarithm, which gives how many times. Each scenario, its median between its smallest and largest value (15 times out of 16 with five). No bootstrap: drawing again from five values gives the same five values.

**The ART, for the two factors and their interaction,** aligned ranks (Wobbrock and others, 2011, as R's ARTool does them), only for the p95 and the CPU of E1 and the times slower of E3n, on their logarithms, the round as a block; described and not corrected, with its own checks (each aligned column adds up to 0, and the effects it wasn't aligned for give an F of 0). A0 and C′ stay out of it, as do E2 and H2.

**A script and not a notebook** (`analysis/analysis.py`), which reads measures.csv, never Grafana, and writes a report, a CSV and a figure for each hypothesis next to it. In its own image, Python with numpy, scipy and matplotlib by their hashes, outside what the CD builds.

**R as the referee.** An image of R 4.6.2 with ARTool and coin, from the packages of one day, computes the same on 18 datasets, and its answers are in git with the hash of each one. The CI (job `analysis`, waited for by `ci`) compares with them to a millionth, and checks made-up campaigns whose answer is known, the rates of a thousand of them, that its numbers are those of `campaign/tables.py`, and the pilot.

## Consequences

- **With five rounds:** a difference can be shown (p = 0.008, 0.032 after Holm over four), the equivalence of H1 with and without the normal shape, and how much with an interval that covers 97 %. A missing run leaves four against five: p = 0.016 at best, which still passes alone or last in its family.
- **With the two of the pilot, nothing can be shown to differ,** no interval says how much, and the equivalence rests entirely on the normal shape (one degree of freedom). What it says is in the [note](../notas/analysis.md).
- **The number of rounds doesn't change with what this gives.**
- The power that `campaign/tables.py` worked out took the margin as ±log 1.1, a little stricter below than 0.90; what it said doesn't change.
- Not checked until the campaign: a real infinite value, an ART with five rounds of data that aren't made up, and the `ejected` of A, B and C′ as 0 (the rule that gives it came after the pilot, and no gray failure has been measured in them since).
