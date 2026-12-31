# 0037. The analysis in one script, with the tests of scipy

- Status: Accepted. Changes [0032](0032-the-analysis-of-the-campaign.md): how much two scenarios differ, H4b, the two factors, and who does the sums. What each hypothesis compares, its test and its margin don't change
- Date: 2026-12-27

## Context

The statistics of the analysis were written by hand. So there was an image of R to check them, 18 datasets with its answers, made-up campaigns to try the verdicts, and a script to run all of it: seven scripts, 1,196 lines, for three tests that take a paragraph each to explain. The author has to defend it, and asked for what isn't needed to go.

It is changed before the campaign, with only the pilot seen, whose two rounds can't show any difference.

## Decision

**The tests are those of scipy,** a library that everybody uses: `ttest_1samp` twice for the TOST of H1, and `permutation_test` on the ranks for the exact Mann-Whitney of H2, H3, H4a and H4c, ties included. Holm is six lines. There is nothing of our own to compare with R.

**How much, in H2 to H4c: the median of each scenario, and from its lowest to its highest value.** The shift of Hodges-Lehmann and its interval go: with five values, that interval is almost the whole range, and with two there is none ([fault 67](../fault-catalog.md#67-an-interval-that-covers-less-than-it-says)).

**H4b is only described,** in the same way. What it asks is how much the security adds, and the answer is in milliseconds next to seconds.

**The two factors, and whether they mix, with the same tool as H1:** the quotients of each round and their 90 % interval. The security, B / A and D / C together; the resilience, C / A and D / B; and whether they mix, D / C over B / A, where 1 is that the security costs the same with resilience as without it. It replaces the ANOVA of aligned ranks (ART), which said it with an F that has no units. It is still described, with no verdict.

**The check of the CI is two campaigns with their report in git:** the pilot, and one of five rounds made up so that every verdict comes out, with a user that is never served again and a run that is missing. If the report changes, the CI shows what.

## Consequences

- One script of ~230 lines. What has to be known to defend it: the TOST, Mann-Whitney and Holm.
- **The verdicts are the same.** In the pilot, the 13; in 300 made-up campaigns, every p, and 3,886 verdicts of 3,900. The other 14 are of hypotheses with a run missing, where the version before could say «can't» next to a p that could.
- **The factors read almost the same:** in the pilot, whether the interval has 1 inside and whether the ART said «differ» agree in 7 of 9. The two that don't are the mix in the CPU and the resilience with the neighbor. With two rounds neither is worth much.
- An infinite value leaves the factors of H3 without an interval, as it left the ART.
- How often the tests are wrong was simulated once with the version before, and its answer stays in the [note](../notes/analysis.md): scipy does the same tests.
