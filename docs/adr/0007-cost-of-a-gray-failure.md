# 0007. What a gray failure costs: the purchases that fail while it lasts

- Status: Accepted
- Date: 2026-12-02

## Context

E2b provokes a gray failure: for 90 s, one replica of the catalog and its callers drop what they send each other, while its probes pass and Kubernetes keeps it ready and in the Service (`chaos/e2b-gray.yaml`). H4c says that the circuit breaker cuts the errors of such a failure, C against C′. E2, the pod-kill, is measured by two recovery times with the same origin: until the new pod is ready (ADR 0002) and until the user who watches is served as before (ADR 0005). E2b needs a measure of its own, fixed before the campaign, for two reasons:

- **No pod is replaced.** Nothing that Kubernetes does marks a recovery, so there is no first recovery time.
- **The fault lasts what we say.** A pod-kill is over as it happens, and what follows is the recovery. A gray failure is on for 90 s, and the second recovery time, counted from its start, mostly measures those 90 s. With the circuit breaker it also comes out wrong: the replica is ejected within seconds, but gets requests again after 30 s, fails and is ejected again, and "served as before for 30 s" only holds after the last of those returns. Measured in kind: 82 s in C and 107 s in C′, nearly the same, for 15 failed purchases in one and 170 in the other.

The share of page loads that fail has a flaw too: the witness stops a purchase at its first page that fails, so the worse the shop goes, the fewer pages it asks for (472 in C′ where C had 712, in the same 90 s).

## Decision

`k6/mttr.py` gives two numbers for a fault with a duration, from the witness's own record and the start and end of the fault that Chaos Mesh wrote down:

- **The share of the witness's purchases that failed while the fault was on.** It starts two a second whatever the shop does, so ~180 in 90 s in every scenario. This is the number of H4c, and the one that compares the four scenarios under E2b.
- **What the fault left behind:** the seconds from its end until the witness is served as before, by the rule of ADR 0005 (the baseline is still the minute before the fault). 0 if nothing was left.

The failed requests of the load go next to them, from its summary: over the whole measurement, as nothing else fails in it.

**In A and B, with one replica,** E2b runs the same, and the fault falls on the only one: the user can't buy anything for 90 s, and Kubernetes does nothing about it. It isn't left out: A against C′ is what the second replica gives against a gray failure, and C′ against C what the circuit breaker adds to it.

Measured in kind on 2026-12-02, at 20 page loads a second ([`docs/notas/chaos.md`](../notas/chaos.md)): 100 % of the purchases failed in A and B, 81 and 83 % in C′, 8 to 12 % in C (three runs) and 13 % in D.

## Consequences

- H4c is tested on a count of failures, not on a time. E2 keeps the two recovery times.
- The witness needs the catalog several times in a purchase, in the pages and in the order, so a replica that fails half of the calls makes most purchases fail (81 and 83 % in C′), not half of them. The load, one page per iteration, shows less: 10 and 11 % of its requests in the whole measurement in C′, 25 % in A.
- What is left behind depends on the rate. In C′ the witness failed for 17 and 19 s more, as the proxies waited on a connection whose packets were retransmitted ever further apart (fault 20). In A there was nothing: after more than 1,000 calls cut on that connection, the proxy gave it up about a minute into the fault and kept trying new ones, so the first one after the end worked. At the rate of the campaign, the proxies of C′ may get there too. It is reported, and not used for H4c.
- The start of the fault is known to about a second: Chaos Mesh enters the pods one by one (the replica and its callers), in 1.3 s at most here, and the origin is the first of them.

The second recovery time, which E2 keeps: [0005](0005-metric-time-to-served-again.md).
