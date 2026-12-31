# The CI and the CD

*[Español](README.es.md)*

- **CI** (*Continuous Integration*): checking each change automatically before merging it into `main`. It matters because what gets into `main` is deployed: Argo CD reads it from there.
- **CD** (*Continuous Delivery*): taking what was merged to where it runs. Here it is building, testing, scanning, publishing and signing the images, so that in B and D **only what the project built, tested and scanned runs**.

Here is what the pipelines run besides the checks of each service, which are in its `Dockerfile.dev`. Everything runs in Docker, so it gives the same on any machine. Who launches it and when, in [the workflows](../.github/workflows/README.md).

| File | What it is |
|---|---|
| [`run.sh`](run.sh) | Runs `check.sh` in the image that has the tools |
| [`check.sh`](check.sh) | The checks of the platform: the manifests, Terraform, the scripts and the workflows, each one with the tool that knows about it, and whether D fits on the machines of AKS |
| [`scan.sh`](scan.sh) | Looks for vulnerabilities and secrets in the images, with Trivy. In the CI it only informs; in the CD it stops the signature |
| [`publish.sh`](publish.sh) | The CD: pushes the images, scans them and signs them, all of them or none |
| [`mirrors.txt`](mirrors.txt) | The third-party images that run in B and D, and where each one comes from |
| [`Dockerfile`](Dockerfile) | The tools, each one by its digest |

## The checks of the platform

```sh
ci/run.sh       # ~20 s; the first time, it downloads the tools, the schemas and the providers
```

It checks **what is deployed in the cluster, without a cluster and without an Azure account**. It calls each tool and stops at the first one that says no; its last title says which one it was.

| What it looks at | With what |
|---|---|
| That each scenario builds, and has what its factors put there and nothing else | `kubectl kustomize` and the lists `holds` |
| That each field of each object exists and is of its type, also those of Istio and Kyverno | kubeconform |
| Known bad practices. It skips only what is on purpose | kube-linter |
| That the policies let the pods of B and D in, and refuse a bad one | Kyverno |
| **That D with the noisy neighbor fits on the machines of AKS** ([what it adds up](../terraform/README.md#what-fits)) | A sum |
| The rules of Prometheus, Terraform, the scripts and the workflows | promtool, terraform, k6, shellcheck, actionlint |
| That no identifier of the Azure account is in git | `git grep` |

**What only a cluster says:** Pod Security, the quota and the LimitRange in action, where each pod lands and whether the shop works. For that there are kind and the tests of [`e2e/`](../e2e/README.md).

**A new scenario** goes in the lists `holds` of `check.sh`, with what it has to have.

**A new version of a tool** goes in `Dockerfile`, with its digest. `kubectl` follows the cluster; Helm, the one inside Argo CD; the command line of Kyverno, Kyverno. Nobody updates what is pinned automatically: it is done by hand.

## The images

```sh
docker compose -f e2e/compose.yaml build && BUILD=0 e2e/run.sh      # the ten images, and the tests of the shop with them
ci/scan.sh /tmp/reports boutique/frontend:e2e                       # the vulnerabilities of one of them
```

When something that goes into an image is merged into `main`, [`cd.yaml`](../.github/workflows/cd.yaml), in order and stopping at the first thing that fails:

1. builds the ten images, tests the shop with them and pushes them to `ghcr.io/pgr866/boutique`, with a copy of the third-party ones that run in B and D, in `others/`;
2. scans them and **signs all of them or none,** each one only once: a critical vulnerability, a secret or an image where Trivy saw no package stops it;
3. opens a pull request with their digests ([ADR 0028](../docs/adr/0028-the-pull-request-of-the-digests.md)). Its CI waits until the author presses «Approve workflows to run», and **merging it is approving that they are deployed**. Going back is reverting it.

The published ones are in the [page of packages](https://github.com/pgr866?tab=packages) (`boutique/…`). It is the registry of GitHub (**GHCR**), the same one for kind and for AKS, and public: that way it is free and Kyverno reads the signatures without a password.

- **Trivy** compares the list of packages of an image with the known vulnerabilities, which it downloads every day.
- **In the CI it only informs:** a vulnerability is published any day about code that nobody has touched, and blocking would stop the pull request of someone who didn't cause it. The one that blocks is the CD.
- **«I haven't looked» is never «there is nothing»:** if Trivy sees no package in an image, it doesn't pass.

### The signature

- **What it is:** a piece of cryptographic data tied to the **digest** of the image (the fingerprint of its content), which says who published it. If one bit changes, the digest changes and the signature is no longer good.
- **Without a key to steal** (*keyless*): the job asks GitHub for a signed paper that says who it is ([OIDC](../terraform/README.md#github-gets-in-without-a-password)), **Sigstore** exchanges it for a certificate of ten minutes, **cosign** signs, and the signature stays in a public log that can't be rewritten.
- **What it says:** «built by the CD of `main`, tested and scanned with nothing critical, for exactly this digest». Not that the image is safe forever.
- **The boundary is who signs, not who pushes:** any workflow can push an image, but only `cd.yaml` in `main` produces the signature that [Kyverno](../kustomize/policies/README.md) believes.
- Each image also has its **SBOM** (*Software Bill of Materials*): the list of everything it contains.

**Check it** as Kyverno does, with the image of `frontend` that is in git:

```sh
docker build --quiet --target cosign --tag ci-cosign ci
IMAGE=$(kubectl kustomize kustomize/overlays/b | grep -o 'ghcr.io/pgr866/boutique/frontend@.*')
docker run --rm ci-cosign verify --certificate-oidc-issuer https://token.actions.githubusercontent.com \
  --certificate-identity https://github.com/pgr866/microservices-demo/.github/workflows/cd.yaml@refs/heads/main "$IMAGE"
```

### Try the CD on this computer

Against a local registry, with a test key. It writes the component of the images: at the end it has to be left as it was.

```sh
docker run -d --rm -p 127.0.0.1:5000:5000 --name registry registry:3
docker build --target cosign --tag ci-cosign ci
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD:/k" -w /k -e COSIGN_PASSWORD= -e HOME=/tmp ci-cosign generate-key-pair
export IMAGES=localhost:5000/boutique TAG=test COSIGN_PASSWORD=
docker compose -f e2e/compose.yaml build && BUILD=0 e2e/run.sh
ci/publish.sh --key cosign.key --tlog-upload=false --use-signing-config=false --allow-http-registry
git restore kustomize/components/images-ghcr && rm cosign.key cosign.pub
```

## The staging

A test environment where the images of the pull request of the digests are deployed **before merging it**.

```sh
gh workflow run staging.yaml -R pgr866/microservices-demo      # during a session in Azure; the author approves it
```

- **It is scenario B, in `boutique-staging`,** because it has all the security of production, which is what a change of images breaks.
- **Argo CD deploys it,** with the last commit of the pull request. When everything is healthy the tests of [`e2e/`](../e2e/README.md) run inside the cluster, and at the end it is deleted, whether it passes or not ([ADR 0030](../docs/adr/0030-the-staging-and-the-way-into-the-cluster.md)).
- **It is a limitation:** the job gets into the cluster as administrator, and what limits it is what the job itself says.

How it is designed, in the notes of the [CI](../docs/notes/ci-platform.md) and the [CD](../docs/notes/cd.md).
