# The analysis: what five rounds can say, and what the two of the pilot say

The campaign gives, for each hypothesis, five numbers of each scenario. The analysis turns them into an answer, with tests fixed before measuring ([ADR 0032](../adr/0032-the-analysis-of-the-campaign.md) and [0037](../adr/0037-the-analysis-with-scipy.md)). It is one script, [`analysis/analysis.py`](../../analysis/README.md), with the tests of `scipy`.

None of the numbers below is a result: they come from two rounds on a laptop, with limits still to be sized.

## What it is

**A small example.** Five runs of A give 30, 31, 32, 33 and 34 ms; five of B, 35, 36, 37, 38 and 39. Every B is above every A. Could that be luck? Ten numbers can be shared out into two groups of five in 252 ways, and if A and B were the same, any of them would be as likely. Only two are as far apart as this one: all five lowest in A, or all five in B. So the chance of seeing this by luck is 2 in 252, 0.008. That chance is the **p-value**, and under 0.05 (5 %) it is taken as a difference. With two runs each, there are 6 ways and 2 are as far apart: 1 in 3, however far apart they are. **Two rounds can't show a difference.**

**Mann-Whitney** is that test, for H2, H3, H4a and H4c. It looks only at the order of the values (their **rank**), not at how big they are, so one wild run doesn't move it, and it assumes no shape.

**TOST is the other way round,** for H1. It has to show that the security costs less than 10 %, and not seeing a difference doesn't show that. So it asks two things, whether the cost is above 0.90 and whether it is below 1.10, each at 5 %. It is the same as the 90 % **interval** of the mean, the range of values that the data don't rule out, fitting between the two. Each round gives a quotient, B / A, and the test uses the five: what moves both scenarios of a round alike goes away. It assumes that the quotients have a bell shape, so the report also says how many of the five are inside the margin.

**Holm** keeps the chance of a false answer at 5 % for a whole hypothesis with several comparisons: the smallest p is multiplied by how many there are, the next by one fewer, and so on.

**The two factors.** The experiment crosses security and resilience, so there is a question more: does the security cost the same with resilience as without it? If it does, D / C and B / A are the same, and one over the other is 1. The report gives that quotient, with its interval, next to the cost of each factor and of the mesh. It describes, and decides nothing.

## Two things that are easy to get wrong

- **A number worse than any isn't a missing one.** If the user is never served again before the run ends, there is no number of seconds. Left empty, the worst run of the scenario would be dropped, and it would look better. So it is written as infinite, and ranks last. Empty is only one that is missing.
- **The block is the round, not the session.** The four scenarios of a round are measured a few minutes apart. In the pilot, the same A used a third more CPU at night than in the afternoon.

## What the pilot says

**H1, the cost of the security.** The CPU for each page is **equivalent** in both pairs: B / A 0.980 (0.964 to 0.997) and D / C 0.965 (0.955 to 0.975). The slowest pages, **inconclusive**: B / A 1.026 (0.965 to 1.091), inside the margin but with p = 0.044 that becomes 0.088 after Holm; D / C 1.056 (0.968 to 1.151), which reaches past 1.10.

**The factors.** The resilience costs 13 % more CPU for each page (the second replica), and doesn't move the slowest pages. As far as two rounds can say, the security costs the same with it as without it. The mesh, which the four pay, makes the slowest pages 2.5 times those of A0, with 1.7 times its CPU.

**H2, H3, H4a and H4c: everything apart, nothing shown.** Every value of one scenario is above, or under, every value of the other, and each comparison says «can't be shown with so few», as it should:

- **H2:** the intruder read the carts in all 20 attempts of A and of C, and in none of B and D.
- **H3:** with the neighbor, the slowest pages of A went 7.9 times slower and those of B 0.85 times (the 0.85 was the short warm-up, fault 57); C 5.3 and D 1.03. Here the factors do mix: the limits help more where there is less else to help.
- **H4a:** with resilience the user doesn't notice the pod-kill (3.7 s in A, 4.0 in B, none in C and D), and the new pod is ready 1.5 s *later*. The two recovery times say different things, and both go in.
- **H4b:** no time of Kyverno, since the pilot is older than [ADR 0022](../adr/0022-the-time-of-the-admission.md).
- **H4c:** with the circuit breaker, 11 % of the purchases fail in the gray failure, against 84 % without it.

## What five rounds can say

- **That two scenarios differ:** p = 0.008 at best, 0.032 after Holm over four. With a run missing, 0.016 at best.
- **That the security costs less than 10 %.**
- **Mann-Whitney doesn't pair the rounds, and pays for it:** paired, five rounds could never show anything. Simulated a thousand times, with rounds that move 3 %, it found a difference that wasn't there 0.1 % of the times, and one of 5 %, 40 % of the times. The differences that it looks for here are of all or nothing, or of eight times.

## How it is checked

`analysis/run.sh check`, in every pull request: two campaigns whose report is in git, the pilot and one of five rounds [made up](../../analysis/data/made-up/report.md) so that every verdict comes out. If the report changes, the CI shows what. Broken on purpose in six ways (another margin, no Holm, another limit for p, a test the other way round, values instead of ranks, an infinite value dropped), it noticed the six.

The first version did the statistics by hand, checked against R. How it was, and what broke in it, is [in git](https://github.com/pgr866/microservices-demo/blob/e6da8edb/docs/notas/analysis.md); what R found, in [fault 67](../fault-catalog.md#67-an-interval-that-covers-less-than-it-says).

## What stays unchecked until the campaign

- A real infinite value, and five rounds of real data in two sessions.
- How much the rounds of AKS move a scenario, which is what decides how close the TOST gets.
