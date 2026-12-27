# The CI and the CD

What the pipelines run besides the checks of each service, which are in its `Dockerfile.dev`. Everything runs in Docker, so it gives the same on any machine. How it is designed is in the notes of the [CI](../docs/notas/ci-platform.md) and the [CD](../docs/notas/cd.md).

| File | What it is |
|---|---|
| [`run.sh`](run.sh) | Runs the checks of the platform: `check.sh` and then `simulate.py`, in the image with the tools |
| [`check.sh`](check.sh) | The manifests, Terraform, the scripts and the workflows, each one with the tool that knows of it |
| [`simulate.py`](simulate.py), `fake_*.py` | The scripts of Azure, against an Azure, a GitHub and a Terraform that aren't there; and whether what is reserved fits in AKS |
| [`scan.sh`](scan.sh) | Looks for vulnerabilities and secrets in the images, with Trivy. In the CI it only informs; in the CD it stops the signature |
| [`publish.sh`](publish.sh) | The CD: pushes the images, scans them and signs them, all of them or none |
| [`mirrors.txt`](mirrors.txt) | The images of others that run in B and D, and where each one comes from |
| [`terraform.toml`](terraform.toml), [`capacity.toml`](capacity.toml) | What Terraform creates in each folder, and what AKS puts in each machine |
| [`Dockerfile`](Dockerfile) | The tools, each one by its digest |

## The checks of the platform

```bash
ci/run.sh                       # all of them; the first time it downloads the charts, the schemas and the providers
ci/run.sh check                 # only check.sh, in some seconds
ci/run.sh simulate capacity     # only one of the simulations
```

`check.sh` stops at the first tool that says no, and its last title says which one it was.

**A new scenario** goes in the lists `holds` of `check.sh`, with what it has to have.

**A new version of a tool** goes in `Dockerfile`, with its digest. `kubectl` follows the cluster; Helm, the one inside of Argo CD; the command line of Kyverno, Kyverno.

## The images

```bash
docker compose -f e2e/compose.yaml build && BUILD=0 e2e/run.sh      # the ten images, and the tests of the shop with them
ci/scan.sh /tmp/reports boutique/frontend:e2e                       # the vulnerabilities of one of them
```

When something of an image is merged into `main`, [`cd.yaml`](../.github/workflows/cd.yaml):

1. builds the ten images, tries the shop with them, and pushes them to `ghcr.io/pgr866/boutique`, with a copy of those of others that run in B and D;
2. scans them, and **signs all of them or none:** a critical vulnerability, a secret or an image where Trivy saw no package stops it;
3. opens a pull request with their digests ([ADR 0028](../docs/adr/0028-the-pull-request-of-the-digests.md)). Its CI waits until the author presses «Approve workflows to run», and merging it is the approval to deploy them.

To try the CD against a registry of this computer, with a key of test. It writes the component of the images: put it back at the end.

```bash
docker run -d --rm -p 127.0.0.1:5000:5000 --name registry registry:3
docker build --target cosign --tag ci-cosign ci
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD:/k" -w /k -e COSIGN_PASSWORD= -e HOME=/tmp ci-cosign generate-key-pair
export IMAGES=localhost:5000/boutique TAG=test COSIGN_PASSWORD=
docker compose -f e2e/compose.yaml build && BUILD=0 e2e/run.sh
ci/publish.sh --key cosign.key --tlog-upload=false --use-signing-config=false --allow-http-registry
git restore kustomize/components/images-ghcr && rm cosign.key cosign.pub
```

## The staging

```bash
gh workflow run staging.yaml -R pgr866/microservices-demo --ref main -f pull=63     # during a session in Azure; the author approves it
python3 azure/staging.py 63                                                          # the same, from here, on the cluster of kubectl
```

Deploys scenario B with the images of that pull request in `boutique-staging`, tries the shop, and deletes it ([ADR 0030](../docs/adr/0030-the-staging-and-the-way-into-the-cluster.md)).
