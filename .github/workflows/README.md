# GitHub Actions Workflows

All workflows run on GitHub-hosted runners, need no cloud credentials and can only read the repository. Every action is fixed by its SHA, with its version in a comment.

- [ci.yaml](ci.yaml): in every pull request and in `main`, whatever they change. Its last job, `ci`, sums up the others and is the check that a pull request has to pass:
  - **The ten services,** a job for each one, with the stages of its `Dockerfile.dev`. Tests, coverage and data races (Go) block; the linter, the format and `govulncheck` (Go) only warn ([the note](../../docs/notas/ci.md)).
  - **`shop`** builds the ten production images, tries the whole shop with them ([`e2e/`](../../e2e/README.md)) and scans them with Trivy, which only warns.
  - **`platform`** checks, without a cluster nor an account, what is deployed and run in it and what is created in Azure: the manifests, Argo CD, the experiment, [`terraform/`](../../terraform/README.md), these workflows and the scripts ([`ci/`](../../ci/README.md), [the note](../../docs/notas/ci-platform.md)). All of it blocks.

  A new job goes in the `needs` of `ci`, or the job `ci` fails.
- [helm-chart-ci.yaml](helm-chart-ci.yaml): lints the Helm chart inherited from Google and renders its variations.

It only runs when its files change, and `ci` doesn't wait for it. It goes with what it checks.
