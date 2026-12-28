# 0041. The faults in two short scripts, that only check what gives a run its value

- Status: Accepted. Changes how the faults of [0007](0007-cost-of-a-gray-failure.md) and [0009](0009-the-noisy-neighbor.md) are provoked. What each fault is, when it happens and what is counted don't change
- Date: 2026-12-28

## Context

`chaos/inject.py` provoked the pod-kill and the gray failure, and `isolation/e3.py` the intruder and the noisy neighbor: 631 lines, with 36 places where they could say that a run wasn't valid. They were written while each of those mistakes was being found (faults 39 to 42, and 49 to 52). The author has to defend them, and asked for what isn't needed to go.

**In the 145 runs with a fault that are kept, they complained in one:** a neighbor with a single thread, made wrong on purpose.

## Decision

**A run is valid if what gives it its value happened,** and nothing else is looked at:

| Fault | What has to be true |
|---|---|
| Every one of Chaos Mesh | It reached its pod within 15 s |
| Pod-kill (E2) | There is a new pod ready |
| Gray failure (E2b) | It ended on time, and its pod was ready all the while |
| The intruder | The control got in before and after each attempt, and each «no» comes with packets that a NetworkPolicy dropped |
| The neighbor | It used at least 90 % of its limit or, without one, a quarter of the node |

**One command each, and no check before the load.** A fault that can't happen is found out at its moment, some minutes later.

**The proxy of Redis isn't asked any more who it refused by identity.** In B and D the NetworkPolicy gets there first, always. If one day it didn't, the run wouldn't be valid, and that is what has to be known.

## What is lost

- **The reason, in detail, of a run that isn't valid.** It would have to be looked for by hand.
- **Some minutes,** when Chaos Mesh isn't ready or an experiment is left from another run. The campaign deletes what was left before each run.
- **What each attempt of the intruder was answered,** and how long it took. The note keeps that of [the validation](../notas/isolation.md#the-validation-in-kind).

## Consequences

- From 631 lines to 260, and what the rest reads of them, the same.
- **Made wrong on purpose in kind, each one noticed:** an experiment that picks no pod, a cut that the probes see too, a neighbor with one thread, a control that isn't allowed, an intruder that nobody stopped, and one cut halfway, which left nothing behind.
- **The short plan, again in kind:** the six runs valid at the first try. A and B served the user again 3.9 and 4.6 s after the kill (4.8 and 4.4 the time before); C and D, nothing; the intruder in A and not in B. Kyverno, 19.1 ms with the new pod in B and 4.1 in D.
- **And the two faults that it doesn't have,** with the load: in C, 13 of every 100 purchases failed during the gray failure, with the replica taken out; the neighbor made the slowest pages 6.7 times slower in A, and not slower in B (0.77: with 30 s of warm-up the pages before it are still slow, fault 57).
