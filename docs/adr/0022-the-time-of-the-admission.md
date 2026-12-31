# 0022. The time of the admission of a pod comes from Kyverno and istiod

- Status: Accepted; what Kyverno's time is divided by, replaced by [0025](0025-the-scenarios-run-the-images-of-the-registry.md); the API server isn't read any more since 23 December 2026 (below)
- Date: 2026-12-05

## Context

H4b says that what the security factor adds to the recovery is measured, not assumed to be zero. Most of it would be in the admission of the new pod: before it is stored, the API server runs Pod Security, the LimitRange and the quota inside itself, and asks two webhooks, istiod to add the proxy (the four scenarios) and Kyverno for its policies (B and D; later also the signature of the images, `verifyImages`). Until now it was read from the counters of the API server: how many pods it created and how long they took, a mean over each minute ([`observability/rules.yaml`](../../observability/rules.yaml)).

In AKS the API server is two copies behind one address, each with its own counters, and Prometheus reads whichever answers. In the first session the counter of the pods created went back 27 times in half an hour ([azure-session.md](../notes/azure-session.md#the-first-session)): each time is taken for a restart, and a mean across both copies is a number that means nothing.

Three ways out were weighed:

- **From Kyverno and istiod,** which are ours: one program each, with their own counters per pod, the same in kind and in AKS. They don't see what the API server does inside, nor the way to them and back.
- **The API server, telling one copy from the other** by when each started. The whole admission, as in kind; but it depends on how many copies Microsoft runs and on which one Prometheus reaches, and it could only be tried in the second session. In Azure nothing is developed, it is checked.
- **No time of the admission in AKS,** H4b only with the two recovery times. The simplest; but the milliseconds of the admission don't show in a recovery counted in seconds, and neither would `verifyImages`, which only exists with the real registry.

## Decision

**The number of H4b is what Kyverno took with the new pod,** in kind and in AKS (`kyverno:pod_admission_duration_seconds:mean_rate1m`). Its webhook only looks at the namespaces with security, so in A and C nobody asks it, and that counts as 0; but only if istiod says that there was a new pod to admit. In B and D, without a number of Kyverno, the number is missing, not 0.

**istiod's time to add the proxy goes next to it** (`istiod:sidecar_injection_duration_seconds:mean_rate1m`), the same in the four scenarios: it is not an effect of security, and it is what says that a pod was admitted.

**The API server stays as the whole picture, only where it is one.** Its two rules say nothing where the one that answers has started at another time more than once in half an hour (`process_start_time_seconds`): in AKS, always; in kind, only after a second restart in that time. Not where its counter goes back: that only happens if pods were created in between (fault 59). What it does inside (the quota, Pod Security, the LimitRange) is measured in kind, and the memoria says it so.

**The question `counters` of a session keeps asking whether the API server is one,** by the same sign as the rules. In AKS its «no» is only written down, if its rules say nothing; if they still give numbers, it is put right from here. Whether Kyverno and istiod gave a time for the pod of the kill is asked by `kill`.

**Since 23 December 2026, nobody reads the API server,** nor asks `counters`: in AKS, where the campaign runs, its two rules would always be empty, and what they had to say in kind is in the table below and in the [security note](../notes/security.md).

**Tried in kind on 5 December 2026,** a pod-kill of the catalog in each scenario:

| | A | B | C | D |
|---|---|---|---|---|
| Kyverno, by itself | 0 | 8.9 ms | 0 | 3.3 ms |
| The API server, waiting for Kyverno | | 22.5 ms | | 17.5 ms |
| istiod, by itself | 11.2 ms | 24.6 ms | 17.4 ms | 18.1 ms |
| The whole creation, in the API server | 50 ms | 105 ms | 75 ms | 95 ms |

Kyverno tells B and D from A and C; istiod is there in the four.

## Consequences

- H4b in AKS doesn't see the quota nor Pod Security. In kind they were 0.1 ms to ~15 ms per pod (security note; under 1 ms with the mesh), against 3 to 10 s until the new pod is ready.
- What Kyverno says of itself doesn't include the way from the API server to it and back, with its encryption: in kind the API server waited for it 14 to 19 ms more than it says. Kyverno's number is a lower bound of what the security adds to the admission, not all of it; with the mesh, the same happens to istiod. Both are milliseconds against seconds.
- `verifyImages` (Task 10) is inside Kyverno's time, but through a webhook of its own: two questions for each pod, and so Kyverno's time is now divided by the pods ([ADR 0025](0025-the-scenarios-run-the-images-of-the-registry.md)).
- Three replicas of Kyverno in AKS are three targets, each with its counters: a rate for each and then a sum, so their number doesn't matter.
- The series of istiod are born with the first pod it injects: before that, empty is right.
- [The design](../experiment.md) (H4) and the numbers of H4b in [`analysis/analysis.py`](../../analysis/analysis.py) say it so.
