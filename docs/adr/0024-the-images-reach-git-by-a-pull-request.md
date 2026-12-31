# 0024. The digests that the CD publishes reach git by a pull request of the CD

- Status: Accepted; when it is opened and how its CI runs, in [0028](0028-the-pull-request-of-the-digests.md), without the cluster; an action opens it, and there is no `ci/jobs.toml`, since [0038](0038-the-tools-check-and-sign.md)
- Date: 2026-12-05

## Context

Argo CD only deploys what is in git. The images of a scenario in AKS are in one place, a component with each image by its digest, which Argo CD adds to each scenario ([Task 8](../platform.md#task-8-scenarios-kustomize)); for the first session it was written by hand in a branch. The CD has to write it after each publication that is to be deployed. And `main` takes no direct commit, from nobody, and only by a pull request with the CI green: it is the real boundary of what Argo CD deploys ([argocd.md](../notes/argocd.md)).

Three ways were weighed:

- **A pull request of the CD,** with only the component changed. `main` keeps its rule; the CI checks the digests, and merging it is the approval to deploy.
- **An exception in `main`** for a key of the CD (a deploy key or an application of GitHub) that writes without a pull request. One commit, no pull request; but a key kept as a secret that writes in `main` without the CI, and whoever steals it decides what Argo CD deploys.
- **A branch of deployment:** `main` plus the digests, written by the CD, and read by Argo CD. No exception and no pull request; but what is deployed isn't `main`, and the tag of the campaign would be on that branch.

## Decision

**A pull request of the CD** (decided by the author). It changes only the component of the images, and only when there are new ones to deploy. The CI runs on it as on any other, and its merge is the approval. A merge that only changes the component doesn't build again.

It is built in the branch that needs the cluster (step 6 of Task 10), with the approval and the staging namespace.

## Consequences

- **One more pull request each time the images change.** The code of the services is frozen: it will be little.
- **GitHub doesn't run the workflows of a pull request opened with the token of a workflow,** so that a workflow can't wake up another one forever. The CD will have to start the CI on it by hand, which that token may do. To be tried in that branch.
- **The repository has to allow GitHub Actions to open pull requests,** a setting that only the author can change.
- **The job that writes the pull request isn't the one that signs:** whoever may write in the repository doesn't sit next to the paper that signs. Both go in `ci/jobs.toml`, each with its rules.
- **The tag of the campaign is on `main`,** with its component inside. Going back is reverting that pull request.
