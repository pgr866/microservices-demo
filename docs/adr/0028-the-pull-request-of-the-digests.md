# 0028. The pull request of the digests: opened by every CD that signs, on one branch, with the CI asked for by the CD

- Status: Accepted
- Date: 2026-12-17

## Context

[ADR 0024](0024-the-images-reach-git-by-a-pull-request.md) decided that the digests that the CD signs reach git by a pull request of the CD, whose merge is the approval to deploy them, and left three things for when it was built: when it is opened, how the CI runs on it, since GitHub doesn't run the workflows of a pull request opened with the token of a workflow, and the job that writes it, which isn't the one that signs. It was to be built with the staging, in the branch with the cluster; it doesn't need the cluster, and with the registry of GitHub in AKS too ([ADR 0027](0027-aks-reads-the-registry-of-github.md)) it is the same in kind and in AKS.

## Decision

**Every run of the CD that signs opens it, or brings it up to date** (decided by the author): one branch, `cd/images`, written again from the commit that the CD built each time, and one pull request open at most. Its only change is the component of the images, written by `ci/component.py`, which checks each signature before writing it ([`ci/propose.py`](../../ci/propose.py)).

**The CD asks for the CI on it.** GitHub doesn't run by itself the workflows of a pull request opened by a workflow, so that one can't wake up another one for ever; it does run one that is asked for by hand (`workflow_dispatch`), and the check `ci` that `main` requires shows on the commit of the branch. No key and no secret: the token of the job may do it.

**A job of its own, `digests`,** after the one that signs and in the same workflow: it may push its branch, open the pull request and ask for the CI (`contents`, `pull-requests` and `actions`, to write), and nothing else; not the paper that signs, nor the packages. It is on [`ci/jobs.toml`](../../ci/jobs.toml), with its rules.

**Its merge doesn't build again:** the CD doesn't run for the component. The CI checks it, since a CD that ran for it would open another pull request at each merge, for ever.

**The repository lets GitHub Actions open pull requests,** a setting that only the author can turn on. Without it, the CD says so and fails.

## Consequences

- **A pull request each time that the images change.** The code of the services is frozen: it will be little. Every build gives other digests, also with the same code, so a CD that runs again proposes again.
- **Merging it is the approval, and it deploys nothing by itself:** the scenarios take the images when they are deployed again ([ADR 0008](0008-scenarios-deployed-on-request.md)), and the one that plays production, when there is one, within 3 min.
- **The commit of the branch is of the job** (`github-actions[bot]`), not of a person: who approves is who merges.
- **What only main tries:** that GitHub lets the token open the pull request and ask for the CI, and that the check counts for the rule of `main`. Seen on the first run after merging this.
