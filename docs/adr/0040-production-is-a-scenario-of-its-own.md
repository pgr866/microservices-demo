# 0040. Production is a scenario of its own, with every measure in use

- Status: Accepted. Replaces which scenario plays production in [0026](0026-the-public-entrance.md), [0029](0029-the-cd-with-the-cluster.md) and [0030](0030-the-staging-and-the-way-into-the-cluster.md), and where the autoscaler of [0034](0034-the-demo-of-the-autoscaler.md) lives. That there is none by default nor in the campaign, and that the author starts the staging, don't change
- Date: 2026-12-28

## Context

Production was one of the scenarios that are measured, the one that a session named: C, planned for the second session of Azure. It had no security, because D didn't fit next to a staging. The author wanted to see every measure of the project in real use at once.

And it was hard to explain: a value with the name of a scenario went from a script of 40 lines to a patch of the template of the ApplicationSet and to the entrance, and the six scenarios carried a permission for the entrance that only one of them used.

## Decision

**An overlay of its own,** [`kustomize/overlays/production`](../../kustomize/overlays/production/kustomization.yaml), in `boutique-production`, that is never measured (decided by the author): the mesh, the security and the resilience of D, without Chaos Mesh, and with three things that no scenario has:

- **The public entrance.** Only its namespace lets it in.
- **The autoscaler of `frontend`,** from 2 pods to 4, which is what fits in AKS. git doesn't say how many pods `frontend` has: Argo CD only compares what git says, so it doesn't fight the autoscaler (fault 72).
- **A circuit breaker for every service,** in one rule. Until now, only the catalog had it, since it is the one that E2b breaks.

**One value, `production`, true or false,** and one command to change it ([`argocd/README.md`](../../argocd/README.md#production)). With it, Argo CD installs production and the entrance, both following git by themselves. Without it, neither is there, also in kind.

**The staging is still B, and it reserves less CPU:** 10m for each app, with the limits of B. With what B reserves, it doesn't fit next to production in AKS.

## Consequences

- **Nothing that is measured changes.** The six scenarios lose the permission for the entrance, an object with no pod.
- **It fits in AKS, with little room:** production reserves 2,890 of the 3,280m that the two machines of the shop have free, and the staging 330m more. With the autoscaler at its 4 pods, the staging doesn't fit, and would wait. The requests of Task 8 can only grow: look at it again then.
- **Tried in kind, with the nodes left with the room of AKS:** up in 26 s; the page by HTTPS, and the 30 checks of `smoke.js` through the entrance; the staging next to it, 81 checks right, in 56 s; with 80 page loads a second, from 2 to 4 pods and Argo CD `Synced`, and a commit that changed `frontend` in the middle, 0 of 11,193 page loads failed; the campaign refusing to start; and all of it gone in 19 s.
- **The ten services renewed at once** take ~2 min, waiting for each other's room: 0 of 969 page loads failed.
- **A healthy pod may be ejected:** with Redis killed, `cartservice` answers errors that aren't its own, and one of its two pods was put out. It cost the user nothing: never more than half are out.
- **What the new circuit breakers don't see:** calls that nobody answers. Only the catalog has a deadline of 1 s for each call, which turns silence into a failure; the others see calls that are refused.
- **Not tried:** in AKS, and those circuit breakers with a gray failure of a service that isn't the catalog.
