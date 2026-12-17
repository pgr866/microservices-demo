# GitHub Actions Workflows

All workflows run on GitHub-hosted runners and can only read the repository, but three jobs, listed in [`ci/jobs.toml`](../../ci/jobs.toml): the one that gets into Azure, the one that pushes and signs the images, and the one that opens the pull request with them. No password of any cloud is kept here: [infra.yaml](infra.yaml) is let into Azure for what GitHub signs that it is, and [cd.yaml](cd.yaml) signs with that same paper. Every action is fixed by its SHA, with its version in a comment.

- [ci.yaml](ci.yaml): in every pull request and in `main`, whatever they change. In the pull request of the images of the CD, GitHub holds it until the author approves it. Its last job, `ci`, sums up the others and is the check that a pull request has to pass:
  - **The ten services,** a job for each one, with the stages of its `Dockerfile.dev`. Tests, coverage and data races (Go) block; the linter, the format and `govulncheck` (Go) only warn ([the note](../../docs/notas/ci.md)).
  - **`shop`** builds the ten production images, tries the whole shop with them ([`e2e/`](../../e2e/README.md)) and scans them with Trivy, which only warns.
  - **`platform`** checks, without a cluster nor an account, what is deployed and run in it and what is created in Azure: the manifests, Argo CD, the experiment, [`terraform/`](../../terraform/README.md), these workflows and the scripts ([`ci/`](../../ci/README.md), [the note](../../docs/notas/ci-platform.md)). All of it blocks.

  A new job goes in the `needs` of `ci`, or the job `ci` fails.
- [infra.yaml](infra.yaml): by hand, from `main`, and the author approves it. It gets into Azure, says what its identity may do there and what it may not, and plans the cluster, without creating anything ([`azure/`](../../azure/README.md), [the note](../../docs/notas/terraform.md)).
- [cd.yaml](cd.yaml): when something that goes into an image is merged into `main`, or by hand from `main`. It builds the ten images, tries the shop with them, pushes them to the registry of GitHub with the four of others that run in B and D, scans them there, and signs them with the list of what each one carries, all of them or none ([`ci/`](../../ci/README.md#the-cd), [the note](../../docs/notas/cd.md)). Kyverno lets into B and D only what it signed. Then its job `digests` opens the pull request that takes those images to git, by their digest: its CI runs once the author approves it, and merging it is the approval to deploy them, and doesn't build again.
- [helm-chart-ci.yaml](helm-chart-ci.yaml): lints the Helm chart inherited from Google and renders its variations.

The last one only runs when its files change, and `ci` doesn't wait for it. It goes with what it checks.
