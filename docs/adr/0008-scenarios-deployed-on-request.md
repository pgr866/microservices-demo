# 0008. Argo CD keeps the tools as git says by itself; a scenario, only when a run asks for it

- Status: Accepted
- Date: 2026-12-02

## Context

Argo CD compares what git says with what the cluster has, and can act on the difference by itself: apply each new commit (automated sync), undo what is changed by hand (`selfHeal`) and delete what leaves git (`prune`). That is what one wants from a shop in production. A measurement wants the opposite: that nothing changes while it lasts, whatever the reason. And in kind only two scenarios fit under load, out of six.

What the block measured in kind ([`docs/notas/argocd.md`](../notas/argocd.md)):

- **A commit arrives when it arrives,** up to 3 min after the push, and is applied then: in the middle of a run, a rollout nobody asked for.
- **`selfHeal` works against the experiment or not at all.** It undid in under a second a field that git says, and never saw one that git doesn't mention: in A, which writes no `replicas`, the catalog at 0 stayed at 0, with the application Synced and Healthy. So scaling to 0 the scenarios that aren't measured, the plan until now, would have been undone in C and D and ignored in A and B.
- **Each run starts from an empty Redis,** so its scenario is deleted and deployed again anyway.

## Decision

**The tools** (Prometheus and Grafana, Chaos Mesh, k6's namespace, Istio, Kyverno and its policies) follow their revision of git by themselves, with `prune` and `selfHeal`: they are the platform, and the only way to change them is a commit. Until 23 December 2026, Istio and Kyverno were only installed during a session, to save memory; now they are always there, with the rest.

**The scenarios don't.** An ApplicationSet writes one application per scenario, the six from one definition, without automated sync: Argo CD compares it with git and says how it is, and deploys nothing until it is asked to. `argocd/scenario.py up` asks for it: at the latest commit of its revision, from scratch, and only with the tools synced and healthy. `down` deletes its application, and with it its namespace; the ApplicationSet writes it again, empty. What is up is what was asked for, not a list in git: a commit per run would be dozens of commits, and `main` takes none directly.

**Only the scenario that is measured exists.** The others aren't scaled to 0: they aren't deployed. There is nothing to undo, nothing of theirs in the config that `istiod` sends to each proxy, and no `ignoreDifferences` on `replicas`.

**The campaign is frozen in a tag.** The two applications that hold all the others read their revision from one line; for the campaign it is a tag, so that not even the tools change between its two sessions, whatever is merged into `main` meanwhile.

**A run checks the scenario before and after** (`scenario.py check`, called by `k6/run.sh`): Synced and Healthy at a commit, which goes with the results, and also what Argo CD doesn't look at: no Deployment changed since it was created, every replica available, the proxy in every pod, and no sync of anything during the run. Otherwise the run isn't valid.

## Consequences

- Nothing puts back what breaks in a scenario during a run but Kubernetes itself, which is what is measured.
- The deployment of a scenario costs each run about a minute in kind (14 to 32 s to delete the previous one and 20 to 45 s until the new one is ready), as it did with `kubectl`.
- A scenario that is up isn't updated by a commit: it stays at its own until it is asked for again, and shows OutOfSync meanwhile.
- The continuous delivery of Task 10 does want a commit to arrive by itself. It will turn the automated sync on for the one scenario that plays production, outside the campaign.
- A tool can't be changed by hand to try something: it is put back within seconds, also the scripts of k6 (fault 47). To try a branch, the applications are pointed at it ([`argocd/README.md`](../../argocd/README.md#another-revision)).
