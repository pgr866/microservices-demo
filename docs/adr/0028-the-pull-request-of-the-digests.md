# 0028. The pull request of the digests: opened by every CD that signs, on one branch, and its CI approved by the author

- Status: Accepted; it is opened by an action, and not by a script of ours, since [0038](0038-the-tools-check-and-sign.md)
- Date: 2026-12-17

## Context

[ADR 0024](0024-the-images-reach-git-by-a-pull-request.md) decided that the digests that the CD signs reach git by a pull request of the CD, whose merge is the approval to deploy them, and left three things for when it was built: when it is opened, how the CI runs on it, since GitHub doesn't run the workflows of a pull request opened with the token of a workflow, and the job that writes it, which isn't the one that signs. It was to be built with the staging, in the branch with the cluster; it doesn't need the cluster, and with the registry of GitHub in AKS too ([ADR 0027](0027-aks-reads-the-registry-of-github.md)) it is the same in kind and in AKS.

## Decision

**Every run of the CD that signs opens it, or brings it up to date** (decided by the author): one branch, `cd/images`, written again from the commit that the CD built each time, and one pull request open at most. Its only change is the component of the images, written by `ci/component.py`, which checks each signature before writing it (`ci/propose.py`).

**The author lets its CI run.** GitHub creates the CI of a pull request opened with the token of a workflow, and holds it until somebody who may write in the repository approves it («Approve workflows to run»), as it does with a first contribution. Then it runs as in any other pull request, and its check is the one that `main` requires. No key and no secret. The first version asked for the CI by hand (`workflow_dispatch`), as GitHub's documentation suggested: it ran green and didn't count for the pull request (below), so it went.

**A job of its own, `digests`,** after the one that signs and in the same workflow: it may push its branch and open the pull request (`contents` and `pull-requests`, to write), and nothing else; not the paper that signs, nor the packages, nor to start other workflows. It is on `ci/jobs.toml`, with its rules.

**Its merge doesn't build again:** the CD doesn't run for the component. The CI checks it, since a CD that ran for it would open another pull request at each merge, for ever.

**The repository lets GitHub Actions open pull requests,** a setting that only the author can turn on. Without it, the CD says so and fails.

## Consequences

- **A pull request each time that the images change.** The code of the services is frozen: it will be little. Every build gives other digests, also with the same code, so a CD that runs again proposes again.
- **Merging it is the approval, and it deploys nothing by itself:** the scenarios take the images when they are deployed again ([ADR 0008](0008-scenarios-deployed-on-request.md)), and the one that plays production, when there is one, within 3 min.
- **The commit of the branch is of the job** (`github-actions[bot]`), not of a person: who approves is who merges.
- **Two clicks of the author before production gets new images:** let the CI run, and merge. The first is a look at what the CD proposes; the second, the approval.
- **Seen on the first run, after merging:** the token opened the pull request and asked for the CI. GitHub had also created the CI of the pull request, held for an approval, and the one asked for by hand, green on the same commit, didn't count: the pull request showed no check, and the rule of `main` blocked it. The CI asked for by hand, and its permission, went in the next pull request. Then the author approved the CI of the pull request, which ran green and let `main` take it, and merged it: only the CI of `main` ran after, not the CD.
