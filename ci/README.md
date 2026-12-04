# The checks of the CI that aren't of a service

What [`ci.yaml`](../.github/workflows/ci.yaml) runs in its jobs `shop` and `platform`, and how to run it on any machine with Docker. How it is designed, what can't be known without a cluster and where each tool is green without having looked: [the note](../docs/notas/ci-platform.md). The checks of each service are in its `Dockerfile.dev`.

## The platform

```bash
docker build --tag ci ci
docker run --rm --volume "$PWD:/repo:ro" ci
```

From the root of the repository. The first time it downloads the charts and the schemas; with `--volume "$HOME/.cache/ci:/cache" --user "$(id -u):$(id -g)"` and that folder created, they stay for the next one. With names after `ci`, only those checks:

| Check | What it looks at |
|---|---|
| `render` | Every folder of Kustomize renders, no file is left out of them, and each scenario holds what its factors say ([`check_render.py`](../kustomize/tests/check_render.py)) |
| `argocd` | Each application is within its project, the ApplicationSet has every scenario, and each chart gives the same twice |
| `values` | Each value of `kind/*-values.yaml` is one that its chart has |
| `schemas` | Each field of each object, with the schemas of the versions installed |
| `linter` | `kube-linter` finds what [`kube-linter.toml`](kube-linter.toml) says, and nothing else |
| `kyverno` | The policies of `kustomize/policies` over each scenario, and over [a bad pod](refused-pod.yaml) |
| `queries` | The rules of Prometheus, the queries of the dashboards, and whether what they read is kept |
| `k6` | Each script of k6 loads |
| `plans` | Each plan of `campaign/` can be read |
| `workflows` | `actionlint` |
| `scripts` | The shell scripts (`shellcheck`) and those in Python (`ruff`) |

**A new finding of `kube-linter`** is fixed, or goes in `kube-linter.toml` with how many there are, in which scenarios, and why. One that isn't there any more leaves the file.

**A new version of a tool** goes in [`Dockerfile`](Dockerfile), with its digest. Three follow something else: `kubectl`, the cluster; Helm, the one inside of Argo CD; the command line of Kyverno, Kyverno.

## The images

```bash
docker compose -f e2e/compose.yaml build
BUILD=0 e2e/run.sh
python3 ci/images.py
```

Builds the ten production images, tries the shop with them ([`e2e/`](../e2e/README.md)) and scans the same ones with Trivy. It only informs: what it finds can be published on any day. "Not scanned" isn't "nothing".
