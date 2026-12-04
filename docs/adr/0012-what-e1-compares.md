# 0012. What E1 compares: the slowest pages at the rate of the campaign, between scenarios that differ in one thing

- Status: Accepted; its warm-up, replaced by [0013](0013-the-warm-up.md)
- Date: 2026-12-03

## Context

E1 loads each scenario in steps, with no fault, and H1 says that the security factor doesn't make the latency or the consumption relevantly worse. ADR 0006 fixed the rate of the campaign; what E1 compares, at which rates and how close is "the same" was still open. Three things can be taken one for another:

- **The mesh,** which is in the four scenarios and costs more than anything else.
- **The security** itself: checking identities, admission, limits that nobody reaches.
- **A limit set too low.** A CPU limit doesn't cost anything until it is reached, and then it costs everything. What is measured then is the number someone wrote in a file.

Measured in kind on 2026-12-03, one run each, at 10 to 60 page loads a second, with the limits that B has today, and again in B with a single line changed, the limit of `frontend`, from 200m to 1 CPU ([note](../notas/pilot.md)). The slowest pages (p95):

- **The mesh:** at 20 a second, 14.6 ms in A0 and 38.0 in A, and twice the CPU for each page (20 and 40 ms).
- **The security:** at 20 a second, 39.9 ms in B, 5 % more than A, with the same median (29 ms) and no more CPU.
- **The limit:** from 30 a second on, the limit of `frontend` begins to stop it (7 % of the periods at 30, 71 % at 40, all of them at 50). At 60, B took 233 ms against 45 in A; with that one limit raised, 57.

## Decision

**The steps are half, once and one and a half the rate of the campaign,** which are 30, 60 and 90 % of the saturation of A: 10, 20 and 30 page loads a second in kind, with its 20. Each lasts 2 min, the first 30 s left out, after a warm-up of 1 min like that of any other run, at the rate of the first step: a shop just deployed is slower. The calibration has it too from now on, since it compares every step with the first. All the steps always run (`STOP=false`), with the load alone, without the witness.

**The number is the p95 of the step at the rate of the campaign,** exact, from the summary of k6. **What is compared is its quotient between two scenarios of the same round that differ in one thing:**

- **B / A and D / C: the security. This is H1.** It holds if the quotient is between 0.90 and 1.10: a margin of 10 % either way, fixed here. That they can't be told apart isn't enough (with few runs, nothing can): it has to be shown that the difference, with its uncertainty, fits in the margin.
- **The consumption,** the same way and with the same margin: the CPU that the whole scenario uses for each page (apps and proxies), from Prometheus, over the part of the step whose last minute is all within it.
- **A / A0: the mesh.** It belongs to no hypothesis, and has no margin: it is the price that the four pay.

**The other two steps aren't tested.** They say whether a difference grows with the load, which is what a limit does and the security doesn't.

**A limit that is reached isn't the security.** Before the campaign, with the limits sized for its rate (Task 8), no container of B and D may be stopped by its limit in more than 5 % of its periods at the last step. The share goes with the results of each step, and if it is over, it is said next to the number.

## Consequences

- With the limits of today, E1 is only worth something in kind up to 20 a second: at 30 the limit of `frontend` is already over the 5 %, and the pilot shows it on purpose.
- Task 8 has a criterion for its limits: one and a half the rate of the campaign without being stopped. What each service uses there is in the results of E1 in A, which has no limits.
- The p95 of a step comes from ~2,100 requests, and its own error is small. What makes one run differ from another is the deployment: which pods share a node. Only repeating the run with a new deployment shows it.
- The margin of 10 % is ~4 ms here, which may be about what the same scenario varies between two deployments. How much it does, and how many runs that asks for, is what the pilot has to say.
