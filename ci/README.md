# The checks of the CI that aren't of a service

What [`ci.yaml`](../.github/workflows/ci.yaml) runs in its jobs `shop` and `platform`, and how to run it on any machine with Docker. How it is designed, what can't be known without a cluster and where each tool is green without having looked: [the note](../docs/notas/ci-platform.md). The checks of each service are in its `Dockerfile.dev`.

## The platform

```bash
ci/run.sh
```

The first time it downloads the charts, the schemas and the provider of Azure (280 MB), and keeps them in `ci-cache/` for the next one. With names after it, only those checks:

| Check | What it looks at |
|---|---|
| `render` | Every folder of Kustomize renders, no file is left out of them, and each scenario holds what its factors say ([`check_render.py`](../kustomize/tests/check_render.py)) |
| `argocd` | Each application is within its project, and each object that a chart gives is of a kind and in a namespace that its project lets it write, in kind and in AKS; the ApplicationSet has every scenario and the staging, each chart gives the same twice, and the balancer of Azure probes each port of the public entrance by TCP |
| `values` | Each value of `kind/*-values.yaml` and `aks/*-values.yaml` is one that its chart has |
| `schemas` | Each field of each object, with the schemas of the versions installed, the charts of this repository that an application takes with values of its own (the entrance) and the definitions of Gateway API, read from its repository as Argo CD does (with `git`) |
| `linter` | `kube-linter` finds what [`kube-linter.toml`](kube-linter.toml) says, and nothing else |
| `kyverno` | The policies of `kustomize/policies` over each scenario as Argo CD deploys it, with the images of the registry, and over [a bad pod](refused-pod.yaml). The one of the signature can't be tried without the registry: `published` checks the signatures, and `jobs` what it asks |
| `terraform` | Each folder of [`terraform/`](../terraform/README.md) is valid for its provider, with its version fixed, passes its tests with an Azure that isn't there, creates what [`terraform.toml`](terraform.toml) says, and is like kind where it has to be; and the Job that deletes what Argo CD wrote by itself runs the `kubectl` of [`Dockerfile`](Dockerfile), by its digest |
| `jobs` | Only the jobs of [`jobs.toml`](jobs.toml) may write or ask GitHub for the paper that says who they are, each one with its rules: the three that get into Azure, by hand, from the environment that is approved, each with what it may tell Terraform, and `create` only after `plan` and with what it approved; the CD, only from `main`, with no environment, no secret and no code of others, and believed by its policy, of every image, and by nobody else; the job that opens its pull request, after the one that signs and without its paper, with nothing but its branch and the pull request to write, and a workflow that doesn't run for what it writes; and the staging, by hand, from the environment that is approved, without the secret of the state, nothing that writes in GitHub, what is typed never in its command, and only what [`azure/staging.py`](../azure/staging.py) may write in the cluster, which is what this file says; and a round of the campaign, by hand, from the environment that is approved, one round after another, only the commit that `plan` checked with the code of `main`, and in the storage of the state only what [`campaign/pipeline.py`](../campaign/pipeline.py) may write. Tried by giving those things to others, 68 ways, each one noticed |
| `published` | Every image that runs in B, D and the staging, as Argo CD deploys them, goes out of the CD: those of the shop by their digest in the registry, and the copies of [`mirrors.toml`](mirrors.toml), one more or one less noticed; and each one, signed by the CD of `main`, asked to the registry and to Sigstore as Kyverno will ask |
| `proposal` | [`propose.py`](propose.py), to a GitHub and a repository that aren't there: the pull request of the images opened once, brought up to date the next time, nothing with the same images, saying that its CI waits for an approval, and only its branch pushed; and a no, saying why, to an image that isn't signed, a repository that doesn't let Actions open pull requests and a GitHub that doesn't say which are open |
| `gate` | `publish.py`, to a Trivy and a registry that aren't there: it signs all of them or none, and says why, with a critical vulnerability, a secret, an image not read whole, no list of vulnerabilities, or what isn't what was tried; and a push that the registry refuses in passing is tried again, up to three times |
| `infra` | [`azure/infra.py`](../azure/infra.py), to [a GitHub and an Azure](fake_infra.py) that aren't there: yes as it has to be, and no to each thing that is different, without an identifier in what it prints; and never told to Terraform what would apply without a plan that it compared, or plan less than a whole folder |
| `pipeline` | The same script creating and destroying, against that Azure and [a Terraform](fake_terraform.py) that aren't there: only the plan that was approved and compared, and a no, with its reason, to a plan changed once approved, something created between the approval and the create, a cluster that doesn't take the pass, Argo CD that doesn't go, a role that can't delete, among sixteen things; a create cut halfway and a destroy cut, repeated, go on; and the way into the cluster, written for Terraform, left nowhere |
| `staging` | [`azure/staging.py`](../azure/staging.py), to [a GitHub, an Azure and a cluster](fake_staging.py) that aren't there: yes as it has to be, no to each of 18 things that are different (a pull request merged, of another branch, with another file, behind `main` or with its CI not green; no cluster; a scenario up that leaves no room, D as production, a run going on; the test failed, a pod refused, a cut halfway), and the staging taken down whenever it went up, writing only the sync and the deletion of its application. Its fake is read from the repository: the image copies only the files of its `Dockerfile`, which the CD builds from |
| `experiment` | [`campaign/pipeline.py`](../campaign/pipeline.py), to [a GitHub, an Azure, a storage and a campaign](fake_experiment.py) that aren't there: the job `plan` yes as it has to be and no to 11 things (a revision out of the history of `main`, a plan with `[machine]`, a session that isn't there...); a round yes as it has to be, and no to 13 things (another branch, nobody who approves, no cluster, the storage that refuses, a run in the storage that leaves its folder, a campaign that can't go on...), what was measured kept while it runs and when it is cut, and the campaign with nothing of Azure nor of GitHub; only what a campaign keeps written in the storage, never a state; which round `campaign.py` chooses, when it stops for the time, and that it ends with 2 when it breaks (fault 68). Its fake is read from the repository |
| `autoscaling` | The autoscaler of the demo ([`autoscaling/`](../autoscaling/README.md)) reads the CPU of the app of `frontend` in D and not of the whole pod (fault 71), its minimum is the one of git and its maximum fits in the quota of D with a pod to spare; metrics-server is installed in kind and never in AKS; and its script says yes and no as it has to in 15 runs made up |
| `identifiers` | No number of a subscription, a directory or somebody is in what is public |
| `scanner` | `trivy config` finds in `terraform/` what `terraform.toml` says, and nothing else |
| `bootstrap` | `terraform/bootstrap.sh`, twice, with [an `az` and a `gh` that only remember](fake_azure.py): it gives the permissions of `terraform.toml` and no others, and the second time it creates nothing |
| `session` | The questions of a session in Azure ([`azure/`](../azure/README.md)), to [an AKS](fake_aks.py) and [an Azure](fake_azure.py) that aren't there: yes to what Terraform plans, and no to each thing that is different or that is left |
| `steps` | [`terraform/session.py`](../terraform/session.py), to [a Terraform](fake_terraform.py) and an Azure that aren't there: a whole session, applying only the plan that was checked, and a no to a resource more, one less, another name, a state that isn't the expected one, a pass without the second factor and a plan changed once checked, among others |
| `net` | [`terraform/net.py`](../terraform/net.py), going off against the same: it destroys what `terraform.toml` says, in its order, never the budget, and then asks Azure. With the order changed or a folder left out, it has to notice |
| `capacity` | What is reserved fits in the three machines of AKS, with what Azure puts in them ([`capacity.toml`](capacity.toml)): each pod as the scheduler counts it, with what the LimitRange of B and D gives to whoever says nothing, and each scenario with each part of E3, the neighbor or the three pods of the intruder together; and the proxy of the public entrance, which istiod makes from its Gateway, next to cert-manager; and the staging of the CD next to what may play production meanwhile, A or C |
| `queries` | The rules of Prometheus, the queries of the dashboards, and whether what they read is kept |
| `k6` | Each script of k6 loads |
| `plans` | Each plan of `campaign/` can be read |
| `ci` | The CI itself: `ci` waits for every other job and none is given as passed, no other workflow runs in the pull requests, every service of `src/` is in the matrix, and tests and data races block. Tried with 13 ways of letting something through, each one noticed |
| `workflows` | `actionlint`; and each action by the SHA of its commit, and each image of [`Dockerfile`](Dockerfile), of the pipeline of the experiment and of the analysis by its digest, and what they download by its hash |
| `scripts` | The shell scripts (`shellcheck`) and those in Python (`ruff`) |

**A new finding of `kube-linter`** is fixed, or goes in `kube-linter.toml` with how many there are, in which scenarios, and why. One that isn't there any more leaves the file.

**A new job that writes somewhere or asks for its paper** (to get into Azure, to push or to sign), a new command of Terraform for the one that gets into Azure, or a new write of the staging in the cluster, goes in `jobs.toml`, with the reason.

**A new folder with its state in Azure** goes in `terraform/session.py`, and in what the net destroys, in its place, or in what it never touches (`[net]` in `terraform.toml`).

**A new resource or permission in Azure** goes in `terraform.toml`, with what it is for: the question is whether it has to disappear at the end of each session. **A finding of Trivy,** the same, with its reason.

**A new version of a tool** goes in [`Dockerfile`](Dockerfile), with its digest. Four follow something else: `kubectl`, the cluster; Helm, the one inside of Argo CD; the command line of Kyverno, Kyverno; Terraform, the one that writes the state (`terraform/*/versions.tf`).

## The images

```bash
docker compose -f e2e/compose.yaml build
BUILD=0 e2e/run.sh
python3 ci/images.py
```

Builds the ten production images, tries the shop with them ([`e2e/`](../e2e/README.md)) and scans the same ones with Trivy. It only informs: what it finds can be published on any day. "Not scanned" isn't "nothing".

## The CD

```bash
export IMAGES=ghcr.io/pgr866/boutique TAG=$(git rev-parse --short=12 HEAD)
docker compose -f e2e/compose.yaml build && BUILD=0 e2e/run.sh
python3 ci/publish.py
```

What [`cd.yaml`](../.github/workflows/cd.yaml) runs when something that goes into an image is merged into `main` ([the note](../docs/notas/cd.md)): the ten images, tried with the shop, pushed with the four of others that run in B and D, scanned in the registry, and signed with the list of what each one carries, all of them or none. A critical vulnerability, a secret or an image that Trivy couldn't read whole stops it, and then nothing is signed. It signs with the paper of GitHub, so only there. Anywhere else, against a registry of this computer and with a key of test, which leaves nothing in the public log of Sigstore:

```bash
docker run -d --rm -p 127.0.0.1:5000:5000 --name registry registry:3
docker build --target cosign --tag ci-cosign ci
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD:/k" -w /k -e COSIGN_PASSWORD= -e HOME=/k ci-cosign generate-key-pair
export IMAGES=localhost:5000/boutique TAG=test COSIGN_PASSWORD=
docker compose -f e2e/compose.yaml build && BUILD=0 e2e/run.sh
python3 ci/publish.py --key cosign.key
```

`--summary <file>` adds the table of what went out: each image by its digest, which is what a scenario names. Exit code: 0 if everything went out signed, 1 if something stopped it.

**The images of others** that run in B and D are on [`mirrors.toml`](mirrors.toml), with where each one comes from: the CD copies them from there, and the manifests name the copy. A new one, or another version, goes there first.

## The images of the scenarios

```bash
python3 ci/component.py 84dacc52916f        # the tag of a run of the CD: the first 12 characters of its commit
```

Writes [`kustomize/components/images-ghcr`](../kustomize/components/images-ghcr), which the base of every scenario takes, in kind and in AKS ([ADR 0027](../docs/adr/0027-aks-reads-the-registry-of-github.md)): each image of the shop by the digest that the CD signed from that commit, and Redis by the copy that the CD keeps. It checks each signature as Kyverno will, and if one is missing it writes nothing.

## The pull request of the images

```bash
python3 ci/propose.py 84dacc52916f        # in the CD, after it has signed
```

What the job `digests` of the CD runs, after the one that signs ([ADR 0028](../docs/adr/0028-the-pull-request-of-the-digests.md)): it writes the component with `component.py`, commits it alone on the branch `cd/images`, from the commit that the CD built, pushes it, and opens the pull request or brings up to date the one that is open. **Its CI GitHub holds** until the author approves it in the pull request («Approve workflows to run»), as with a first contribution; then it runs as in any other. Merging it is the approval to deploy those images; its merge doesn't build again. With the same images, it does nothing. It needs the token of the job, so only in GitHub Actions; the CI tries it against a GitHub that isn't there (`proposal`).

**The repository has to let GitHub Actions open pull requests** (Settings, Actions, General, Workflow permissions), a setting of its owner. Without it, the CD says so and fails, and the branch is pushed: the pull request can be opened by hand from it.


## The staging

```bash
gh workflow run staging.yaml -R pgr866/microservices-demo --ref main -f pull=63     # during a session; the author approves it in the page of the run
python3 azure/staging.py 63                                                          # the same, from here, on the cluster of kubectl
python3 azure/staging.py --revision main                                             # without a pull request: what a branch, a tag or a commit has
```

What [`staging.yaml`](../.github/workflows/staging.yaml) runs, by hand, on the pull request of the images ([ADR 0030](../docs/adr/0030-the-staging-and-the-way-into-the-cluster.md)): it looks that the pull request is the one of the CD, has all of `main` and its CI green; gets into the cluster with the pass of Azure ([`azure/infra.py`](../azure/infra.py)); has Argo CD deploy scenario B with those images in `boutique-staging`, next to the production if it is A or C, with the test of the shop as the end of the sync; and takes it down, whether it passed or not, also cut halfway. **In the cluster it may write two things:** the sync of its application and its deletion. The pass is that of an administrator, so that is what limits it, and `jobs` and `staging` look that it stays so. Here it gets in through `kubectl proxy`, as `kubectl` does; in GitHub, by HTTP with the pass. Exit code: 0 if the shop passed its test and nothing is left.
