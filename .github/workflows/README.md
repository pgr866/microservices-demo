# GitHub Actions Workflows

All workflows run on GitHub-hosted runners, need no cloud credentials and can only read the repository. Every action is fixed by its SHA, with its version in a comment.

- [ci.yaml](ci.yaml): in every pull request and in `main`, checks the ten services with the stages of their `Dockerfile.dev`, one job for each. Tests, coverage and data races (Go) block; the linter and the format only warn. Its last job, `ci`, sums up the others: it is the check that a pull request has to pass. How it works, what it can't see and what it takes: [the note](../../docs/notas/ci.md).
- [kustomize-build-ci.yaml](kustomize-build-ci.yaml): checks that `kustomize/` and each combination in `kustomize/tests/` render, and what each overlay of the scenarios holds (`kustomize/tests/check_render.py`).
- [kubevious-manifests-ci.yaml](kubevious-manifests-ci.yaml): validates the Kubernetes manifests with Kubevious.
- [helm-chart-ci.yaml](helm-chart-ci.yaml): lints the Helm chart and renders its variations.
- [terraform-validate-ci.yaml](terraform-validate-ci.yaml): runs `terraform validate` on `terraform/`.

The last four only run when their files change, and `ci` doesn't wait for them: they can't be required as they are, since a required check that doesn't run leaves the pull request waiting.
