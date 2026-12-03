# 0010. What a noisy neighbor costs: the slowest pages while it is on, against the two minutes before

- Status: Accepted
- Date: 2026-12-03

## Context

The noisy neighbor of E3 (ADR 0009) takes CPU from the pods of its node for 2 min, at minute 2 of the measurement. It kills nothing and breaks no call: the recovery times of E2 (ADR 0002 and 0005) and the failures of E2b (ADR 0007) would be 0. What the user may notice is that the shop is slower. H3 says that they notice much less in B and D than in A and C, and needs one number, the same for the four, fixed before the campaign. What makes it easy to get wrong:

- **How slow the shop was already.** B isn't A: its services have CPU limits of their own, and its pages may take longer with no neighbor at all. That is H1, not H3. In milliseconds, the two would be mixed.
- **Another run isn't a good reference.** Between two runs, the scenario is deployed again, its pods land on other nodes, and the machine is in another state.
- **The whole measurement dilutes it.** Of its 5 min, the neighbor is on for 2: the p95 of the five would depend on how long the run is.
- **An error is fast.** A page that fails at once, with a 503, is the fastest of all. If the neighbor broke some, the slowest pages would look better.

## Decision

`k6/slowdown.py` gives, from the witness's own record and from the moments that the neighbor says it started and ended, **how many times slower the slowest pages were while it was on**:

- **While it was on:** the p95 of the page loads of the witness asked for from its start to its end, ~960 pages.
- **Before:** the same over the 2 min before its start, all of them after the warm-up. The same pods on the same nodes, at the same rate, minutes apart.
- **The number is the first divided by the second.** 1 is a neighbor that no one noticed. H3 is tested on it, A and C against B and D.
- **A page that failed counts as one that never came,** slower than any other. With more than 5 % failed there is no p95 to give, and that is said.
- **After,** from 5 s after its end, the same p95, only as a check: if the shop doesn't go back to what it was, what slowed it down wasn't the neighbor, and the run is looked at.

The witness and not the load: it buys twice a second whatever happens, always the same four pages, in a pod of its own. The median goes next to it, and is not used for H3.

**What is 1 worth?** The same two stretches of a run with no neighbor don't give exactly 1. `--start` and `--end` compute it for any run, and the runs without a fault of the campaign say how far from 1 is nothing.

Measured in kind on 2026-12-03, after this was fixed, at 20 page loads a second, two or three runs of each ([`docs/notas/isolation.md`](../notas/isolation.md)): 6.53, 5.60 and 8.46 times in A, 4.26 and 3.90 in C, 1.02, 1.05 and 1.00 in B, 1.00 and 1.02 in D; and with no neighbor, 1.00 in A and 0.92 in B.

## Consequences

- The fault of E3 lasts as long as its baseline, and the minute that is left after it is enough to see the shop go back.
- It says how much, not why. The why is in Prometheus: how long each container had to wait for a CPU (`namespace_pod_container:cpu_waiting_seconds:rate1m`), the CPU that the neighbor used, and how often its limit stopped it. The dashboard of the isolation has them side by side.
- The p95 of Prometheus isn't this one: it is of the last minute, per request and not per page, and from buckets ~9 % apart. It shows the same rise, and this number comes from the file.
- In C and D there are two pods of `frontend`, and the neighbor only has one next to it. In AKS, half of the requests won't meet it, and the p95 may still see it in full, since it only takes one page in twenty.
