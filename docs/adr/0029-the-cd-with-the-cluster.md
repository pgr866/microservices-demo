# 0029. The CD with the cluster: the staging by hand, a production only when it is asked for, and the signature measured as it is

- Status: Accepted; the staging is B and not D, since [0030](0030-the-staging-and-the-way-into-the-cluster.md); production is a scenario of its own, and not C, since [0040](0040-production-is-a-scenario-of-its-own.md)
- Date: 2026-12-17

## Context

What is left of the CD needs the cluster of AKS, which exists only during a session: the staging namespace with D, the scenario that plays production following `main` by itself ([ADR 0008](0008-scenarios-deployed-on-request.md)), and the entrance with its address of the internet ([ADR 0026](0026-the-public-entrance.md)). It is written in the branch after the pull request of the digests ([ADR 0028](0028-the-pull-request-of-the-digests.md)), and tried in the second session. Three things were decided before writing it, and one more about what is measured.

## Decision

**The staging, by hand, during a session** (decided by the author): a job that the author starts on the pull request of the digests while there is a cluster. It gets into Azure with the approval of the environment `azure`, deploys D with those images in a namespace of its own, runs the test of the shop, and deletes it, whether it passed or not. Never by itself: to know whether there is a cluster each run of the CD would have to get into Azure, and wait for an approval also on the days with none; and a merge during the campaign would deploy a D in the middle of a measurement.

**The production, only when it is asked for; none by default** (decided by the author): one value of the session says both which scenario the entrance shows and which one follows `main` by itself. By default none, in kind and in the campaign, which will refuse to measure with one; in the second session, C. It changes ADR 0026, where C was the value by default.

**The time of the signature, measured as it is** (decided by the author). In AKS there are three copies of Kyverno, each with its own memory: the new pod of a pod-kill may go to one that never saw its image, and pay 4 to 6 s. That is what a real cluster with the signature pays, and it is what H4b asks about: the effect of the security on the recovery is measured, not given as nothing. Nothing is warmed before a run. The second session asks how often it happens; if it does, it is a result of H4b, with more spread, and which runs paid it is written down.

## Consequences

- **Two approvals before a production gets new images:** the environment, to try them in the staging, and the merge of the pull request.
- **In kind nothing follows `main` by itself unless a session asks for it,** so the scenarios that are measured are alone, as [ADR 0008](0008-scenarios-deployed-on-request.md) wants.
- **H4b may have two kinds of runs in AKS,** with and without the seconds of the signature. Nothing changes of what is measured in kind, where Kyverno has one copy.
- **Written in the next branch,** and tried against what doesn't exist; the second session says whether it works.
