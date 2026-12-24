# The CI and the CD

What the pipelines run besides the checks of each service, which are in its `Dockerfile.dev`. Everything runs in Docker, so it gives the same on any machine. How it is designed is in the notes of the [CI](../docs/notas/ci-platform.md) and the [CD](../docs/notas/cd.md).

| File | What it is |
|---|---|
| [`run.sh`](run.sh), [`checks.py`](checks.py) | The checks of the platform: the manifests, Argo CD, the experiment, Terraform and the workflows |
| [`images.py`](images.py) | Looks for vulnerabilities in the images, with Trivy. In the CI it only informs |
| [`publish.py`](publish.py) | The CD: pushes the images, scans them and signs them, all of them or none |
| [`component.py`](component.py), [`propose.py`](propose.py) | Write the digests that were signed into git, by a pull request |
| [`Dockerfile`](Dockerfile) | The tools, each one by its digest |
| `*.toml` | What there has to be: [the jobs that may write](jobs.toml), [what Terraform creates](terraform.toml), [what AKS puts in each machine](capacity.toml), [what kube-linter finds](kube-linter.toml) and [the images of others](mirrors.toml) |
| `fake_*.py` | A GitHub, an Azure, an AKS and a Terraform that aren't there, to try the scripts that use them |

## The checks of the platform

```bash
ci/run.sh                     # all of them; the first time it downloads the charts and the providers
ci/run.sh linter plans        # only these
```

**What is deployed**

| Check | What it looks at |
|---|---|
| `render` | Every folder of Kustomize renders, and each scenario has what its factors say |
| `argocd` | Each application stays within its project, and each chart gives the same twice |
| `values` | Each value of `values/` is one that its chart has |
| `schemas` | Each field of each object is one that its kind has |
| `linter` | `kube-linter` finds what `kube-linter.toml` says, and nothing else |
| `kyverno` | The policies let in the pods of B and D, and refuse [a bad one](refused-pod.yaml) |
| `published` | Every image that runs in B and D is signed by the CD |
| `capacity` | What is reserved fits in the three machines of AKS |
| `queries` | The rules of Prometheus and the panels are right, and what they read is kept |

**The experiment**

| Check | What it looks at |
|---|---|
| `k6`, `plans` | Each script of k6 loads, and each plan of `campaign/` can be read |
| `autoscaling` | The demo of the autoscaler reads the app and fits in the quota |
| `experiment` | [`campaign/pipeline.py`](../campaign/pipeline.py), against what isn't there |

**Azure**

| Check | What it looks at |
|---|---|
| `terraform`, `scanner` | Each folder of `terraform/` is valid, passes its tests and creates what `terraform.toml` says; and what Trivy finds in it |
| `bootstrap`, `steps`, `net` | The scripts of [`terraform/`](../terraform/README.md), against what isn't there |
| `infra`, `pipeline`, `staging`, `session` | Those of [`azure/`](../azure/README.md), against what isn't there |
| `identifiers` | No number of the account is in what is public |

**The pipelines**

| Check | What it looks at |
|---|---|
| `ci` | Every service is checked, and what has to block blocks |
| `jobs` | Only the jobs of `jobs.toml` may write or get into Azure, each one with its rules |
| `gate`, `proposal` | `publish.py` and `propose.py`, against what isn't there |
| `workflows`, `scripts` | The workflows, the shell scripts and those in Python; and each action and image by its digest |

**If one says no:** either it is fixed, or what it found goes in its `.toml`, with the reason.

**A new version of a tool** goes in `Dockerfile`, with its digest. `kubectl` follows the cluster; Helm, the one inside of Argo CD; the command line of Kyverno, Kyverno.

## The images

```bash
docker compose -f e2e/compose.yaml build && BUILD=0 e2e/run.sh      # the ten images, and the tests of the shop with them
python3 ci/images.py                                                # their vulnerabilities
```

When something of an image is merged into `main`, [`cd.yaml`](../.github/workflows/cd.yaml):

1. builds the ten images, tries the shop with them, and pushes them to `ghcr.io/pgr866/boutique`, with a copy of those of others that run in B and D;
2. scans them, and **signs all of them or none:** a critical vulnerability, a secret or an image that Trivy couldn't read stops it;
3. opens a pull request with their digests ([ADR 0028](../docs/adr/0028-the-pull-request-of-the-digests.md)). Its CI waits until the author presses «Approve workflows to run», and merging it is the approval to deploy them.

By hand, to write the digests of a run of the CD: `python3 ci/component.py <the first 12 characters of its commit>`.

To try the CD against a registry of this computer, with a key of test:

```bash
docker run -d --rm -p 127.0.0.1:5000:5000 --name registry registry:3
docker build --target cosign --tag ci-cosign ci
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD:/k" -w /k -e COSIGN_PASSWORD= -e HOME=/k ci-cosign generate-key-pair
export IMAGES=localhost:5000/boutique TAG=test COSIGN_PASSWORD=
docker compose -f e2e/compose.yaml build && BUILD=0 e2e/run.sh
python3 ci/publish.py --key cosign.key
```

## The staging

```bash
gh workflow run staging.yaml -R pgr866/microservices-demo --ref main -f pull=63     # during a session in Azure; the author approves it
python3 azure/staging.py 63                                                          # the same, from here, on the cluster of kubectl
```

Deploys scenario B with the images of that pull request in `boutique-staging`, tries the shop, and deletes it ([ADR 0030](../docs/adr/0030-the-staging-and-the-way-into-the-cluster.md)).
