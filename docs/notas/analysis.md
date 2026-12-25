# The analysis: what five rounds can say, and what the two of the pilot say

The last block of Task 12 before the deep review. The campaign will give, for each hypothesis, five numbers of each scenario; the analysis is what turns them into an answer, with tests fixed before measuring ([ADR 0032](../adr/0032-the-analysis-of-the-campaign.md)). It was written now, with the data of the [pilot](pilot.md), because it was the only thing left that could still change what is measured: a number that is missing, or measured wrong, shows when someone tries to analyse it. After the second session of Azure only the rate, the limits, the quota and the digests change.

None of the numbers below is a result. They come from two rounds on a laptop, with limits still to be sized.

## What it is

**A small example.** Five runs of A give 30, 31, 32, 33 and 34 ms; five of B, 35, 36, 37, 38 and 39. Every B is above every A. Could that be luck? Ten numbers can be shared out into two groups of five in 252 ways, and if A and B were the same, any of them would be as likely. Only two are as far apart as this one: all five lowest in A, or all five in B. So the chance of seeing this by luck is 2 in 252, 0.008. That chance is the **p-value**, and under 0.05 (5 %) it is taken as a difference. With two runs each, there are 6 ways and 2 are as far apart: 1 in 3, however far apart they are. **Two rounds can't show a difference.**

**Mann-Whitney** is that test: it looks only at the order of the values (their **rank**), not at how big they are, so one wild run doesn't move it, and it assumes no shape. Values that are equal share their rank (a **tie**), and the 252 ways are counted one by one. **Holm** keeps the chance of a false «they differ» at 5 % for a whole hypothesis with several comparisons: the smallest p is multiplied by how many there are, the next by one fewer, and so on.

**How much,** always next to it. **Hodges-Lehmann:** the median of the 25 differences between a run of B and a run of A, and an **interval**, the range of values that the data don't rule out. An interval says how often it covers the truth; with five against five, this one covers 96.8 %, and with two against two, nothing short of every number covers 95 %. For a quotient, everything is done on the logarithm, so it comes out as how many times.

**H1 is the other way round:** it has to show that the security costs less than 10 %, and not seeing a difference doesn't show that. **TOST** (two one-sided tests) asks whether the cost is above 0.90 and whether it is below 1.10, each at 5 %: the same as its 90 % interval fitting between the two. Here each round gives a quotient, B / A, so the test uses the five quotients, which moves both scenarios of a round alike and takes that away. It assumes the quotients have a bell shape (**normal**); next to it, a check that doesn't: if the true cost were at the margin, each quotient would fall inside with a chance of a half, and all five, 1 in 32. With four or fewer, that can't be under 5 %.

**The ART** (aligned rank transform) says whether each factor, and their mix (the **interaction**: does the security cost the same with resilience as without it?), moves a number, still by ranks. Each effect is first «aligned»: what the other effects explain is taken away, then the values are ranked and go through an ANOVA (an analysis of variance: how much of the spread each factor explains) with the round as a block. It is only for latency and CPU, and described, not decided on.

## How it is done

- `analysis/analysis.py <measures.csv>` reads what [`campaign/results.py`](../../campaign/results.py) wrote, never Grafana, as [`campaign/tables.py`](../../campaign/tables.py) reads it, and writes `report.md`, `results.csv` and a figure for each hypothesis in `results/<plan>/analysis/`. [`analysis/run.sh`](../../analysis/run.sh) runs it in its own image, Python with numpy, scipy and matplotlib by their hashes, which isn't one of those that the CD builds and signs.
- **A number worse than any is infinite, a missing one is empty** (ADR 0032): before, both were empty, and the worst run of a scenario, dropped, would have made it look better. It ranks last, and the ART says it can't.
- **R is the referee.** [`analysis/reference/`](../../analysis/README.md#r-as-the-referee): an image of R 4.6.2 with ARTool and coin computes the same on 18 small datasets, and its answers are in git with the hash of each one. Python gives all 93 of them to a millionth, ties and infinities included.
- **The CI checks it in each pull request** (job `analysis`, waited for by `ci`), in 26 s: R's answers; nine made-up campaigns whose answer is known (a security that costs 3 % comes out equivalent and one of 20 % doesn't, a neighbor that doesn't bother isn't shown to, an interaction planted is found, an infinite value ranks last, a missing run is said, two rounds can't), where every verdict has to come out at least once; a thousand campaigns for each rate; the same numbers as `tables.py`; the pilot; how `results.py` writes infinity and empty; and Holm.

## What measures.csv had, and what it was missing

Before touching anything, what the pilot's measures.csv had, written again by today's reader:

- **No infinite value:** every run gave its number.
- **Empty, and known:** the time of Kyverno and `istiod` of H4b in every run, since the pilot is older than [ADR 0022](../adr/0022-the-time-of-the-admission.md); and the replicas ejected in A, B and C′, since the rule that gives them 0 there came after the pilot. Neither is a test of this block, and the rule hasn't changed since: nothing to measure again.
- Nothing measured wrong. Nothing of what is measured changes in this branch.

## What the pilot says

**H1, the cost of the security.** The CPU for each page is **equivalent** in both pairs: B / A 0.980 (0.964 to 0.997) and D / C 0.965 (0.955 to 0.975). The slowest pages, **inconclusive**: B / A 1.026 (0.965 to 1.091), inside the margin but with p = 0.044 that becomes 0.088 after Holm; D / C 1.056 (0.968 to 1.151), which reaches past 1.10. The two pairs together, 1.041 (1.027 to 1.054) and 0.973 for the CPU. The mesh, which the four pay: 2.5 times the slowest pages of A0 and 1.7 times its CPU. With two rounds, all of it rests on the bell shape, and the check without it needs five.

**The ART** sees the security in the slowest pages (F = 10.8, p = 0.046) and not the resilience; in the CPU, both factors and their mix (the resilience costs a seventh more CPU for each page, the second replica). With three degrees of freedom, a description.

**H2, H3, H4a and H4c: everything apart, nothing shown.** Every value of one scenario is above, or under, every value of the other, and each comparison says «can't with 2 v 2», as it should:

- **H2:** the intruder read the carts in all 20 attempts of A and of C, and in none of B and D.
- **H3:** with the neighbor, the slowest pages of A went 7.9 times slower and those of B 0.85 times (a tenth; the 0.85 was the short warm-up, fault 57); C 5.3 and D 1.03, a fifth. The ART sees the two factors and their mix: the limits help more where there is less else to help.
- **H4a:** with resilience the user doesn't notice the pod-kill (3.7 s less in C than in A, 4.0 in D than in B), and the new pod is ready 1.5 s *later*. The two recovery times say different things, and both go in.
- **H4b:** no time of Kyverno; the user, served again 0.3 s later in B than in A, and the same in D as in C.
- **H4c:** with the circuit breaker, 11 % of the purchases fail in the gray failure, against 84 % without it.

## What two rounds can't say

No difference can be shown (1 in 3 at best), no interval says how much, the equivalence rests on a shape that two values can't show, and the ART has three degrees of freedom. Five rounds can do all of it: a difference shown with p = 0.008 (0.032 after Holm over four), an interval that covers 97 %, the equivalence with and without the shape.

**Mann-Whitney doesn't pair the rounds, and pays for it** (ADR 0032): a thousand made-up campaigns with rounds that move 3 % found a difference that wasn't there 0.1 % of the times, and one of 5 %, 40 % of the times. Here the differences of H2 to H4c are of all or nothing, or eight times, and the one of 5 % is H1's, which is paired.

## How it fails

Each piece broken on purpose, one at a time, and put back; each time, the check that has to notice says why:

| Broken | Said by |
|---|---|
| Ties without their shared rank | `reference`: mw-ties p 0.032 here, 0.071 in R |
| p counting only the ways further away | `reference`: mw-apart p 0 here, 0.008 in R |
| The interval of 2 v 2 as R did before 4.6 | `reference`: mw-two from −0.8 to 0.2 here, every number in R |
| Ranks without aligning them | `reference`: art-crossed, F of the security 12.8 here, 215.8 in R |
| The ART without the round as a block | `reference`: 16 degrees of freedom here, 12 in R |
| A 95 % interval for TOST | `reference` and `pilot` |
| Holm that can go down | `holm`: 0.04 instead of 0.06 |
| A margin other than ADR 0012's | nothing, the first time: every dataset of the referee was near the upper end. With one near the lower end, `reference` |
| No «can't» with two rounds | `known`: «not shown» |
| An infinite value left out | `known`: C larger in no pair, but the interval doesn't reach −∞ |
| A missing run not said | `known`: 4 v 5 with no note |
| The quotient turned over | `tables` and `pilot` |
| An analysis that always says equivalent | `known`: the inconclusive verdict never comes out |
| `results.py` leaving a censored number empty | `reader` |
| A dataset of the referee changed | `reference`: not the data R answered for |
| A version of numpy that isn't the one of its hash | the image doesn't build: «do not match the hashes» |

The interval of two against two is [fault 67](../fault-catalog.md#67-an-interval-that-covers-less-than-it-says): the first version gave from the smallest to the largest difference, as R did before 4.6, which covers 67 % and not the 95 % that it says.

## What stays unchecked until the campaign

- A real infinite value, and how it reads in a report of five rounds.
- The ART with five rounds of real data, in two sessions.
- The replicas ejected as 0 in A, B and C′, and the time of Kyverno in every run of E2 (the short plans gave it, one run each).
- How the rounds of AKS move a scenario, which is what decides how close the TOST gets.

## Pending

- Run it on the campaign: `analysis/run.sh results/<plan>/measures.csv`.
