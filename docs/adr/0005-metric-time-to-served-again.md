# 0005. The second recovery time: until the user is served as before the fault

- Status: Accepted
- Date: 2026-12-01

## Context

H4 compares how long each scenario takes to recover from a fault (E2: a pod-kill of the catalog; E2b: a replica that fails without leaving the Service). AGENTS.md asks for two recovery times (MTTR, mean time to recovery): until the pod is ready again, Kubernetes' view, and until the user who watches is served again, the user's. The first is ADR 0002: the seconds from a pod's creation to ready, from its own timestamps. They differ, and the difference is a result: a pod can be ready while the user still gets errors (a client that waits before connecting again, fault 4), and with two replicas the user may never notice while a pod is replaced.

"Served again" needs a definition fixed before the measurement. A first successful page after the fault isn't enough: during a fault some pages still work (those that don't need the service, or reach a replica still alive), and a single success says nothing. A return to 100 % isn't either: in AKS, at the rate of the campaign, the witness may already lose a page now and then without any fault, and the recovery would never end. And Prometheus can't give it to the second: the witness's counters reach it every 5 s and the rules work over a minute.

The witness (`k6/witness.js`) writes one line per page load: when it was asked for, how long it took, and the answer.

## Decision

`k6/mttr.py` computes it from that record, given the time of the fault (the kill; in the pipeline, the start of the chaos experiment):

- **The baseline** is the witness in the 60 s before the fault: the worst window of 10 s, as the share of its page loads that worked (2xx or 3xx). Only page loads that had ended before the fault: one in flight when the pod was killed belongs to the fault. Usually 100 %.
- **Served again** is the first moment after the fault (the fault itself, or the moment a page load was asked for) from which every window of 10 s that starts within the next 30 s is at least as good as the baseline: back, and staying back for 30 s.
- **The second MTTR** is that moment minus the fault: 0 if the witness never got worse than the baseline.

Measured in kind on 2026-12-01 ([`docs/notas/load.md`](../notas/load.md)): a pod-kill of the catalog in A at 72 page loads a second, the new pod ready at 2 s and the witness, which failed from 0.2 to 2.6 s, served again at 3.1 s; in B, at 4 s and 4.5 s; in D, with two replicas, the new pod ready at 5 s and the witness never touched, 0 s. A freeze of the catalog of 10 s in A, which creates no pod: failures from 0.1 to 9.0 s, served again at 9.5 s.

## Consequences

- The two recovery times share their origin, the fault, and are computed side by side by `mttr.py`, the first from kube-state-metrics in Prometheus and the second from the witness's own record.
- The witness asks for a purchase every 0.5 s, and stops at the first page that fails: during an outage, ~2 page loads a second, so the second MTTR is known to ~0.5 s, about the precision of the first (1 s).
- The window (10 s), the baseline (60 s) and the hold (30 s) are fixed now, before the campaign, and are the same in the four scenarios. A fault that comes back after 30 s of normal service counts as over at the first return.
- It measures success, not latency: a page that works slowly counts as served. The latency during and after the fault is H1's and the witness's p95, apart.

The first recovery time: [0002](0002-metric-time-to-ready.md).
