# Architecture decision records

*[Español](README.es.md)*

Each decision that shapes the experiment or the platform gets a short record here: its context, what was decided and what follows from it. Files are numbered in order (`NNNN-title.md`). A decision that changes isn't rewritten: a new record replaces it, and the old one says `Superseded by NNNN`.

| ADR | Decision |
|---|---|
| [0001](0001-kubernetes-and-cilium-versions.md) | Kubernetes and Cilium versions follow AKS |
| [0002](0002-metric-time-to-ready.md) | Custom metric: time from a pod's creation to ready (H4a, H4b) |
| [0003](0003-metric-throttled-periods.md) | Custom metric: share of periods throttled by the CPU limit (H1, H3) |
| [0004](0004-metric-circuit-breaker-ejections.md) | Custom metric: replicas ejected by the circuit breaker (H4c) |
| [0005](0005-metric-time-to-served-again.md) | The second recovery time: until the user is served as before the fault (H4) |
| [0006](0006-calibration-of-the-rate.md) | The rate of the campaign: 60 % of the saturation of scenario A, by a criterion fixed in advance |
| [0007](0007-cost-of-a-gray-failure.md) | What a gray failure costs: the purchases that fail while it lasts, not a recovery time (E2b, H4c) |
| [0008](0008-scenarios-deployed-on-request.md) | Argo CD keeps the tools as git says by itself; a scenario, only when a run asks for it |
| [0009](0009-the-noisy-neighbor.md) | The noisy neighbor of E3: it reserves 200m, and only its limit changes between scenarios (H3) |
| [0010](0010-cost-of-a-noisy-neighbor.md) | What a noisy neighbor costs: how many times slower the slowest pages were while it was on (H3) |
| [0011](0011-order-and-repetition-of-the-runs.md) | The order of the runs of the campaign, and when one is repeated: never for its number |
| [0012](0012-what-e1-compares.md) | What E1 compares: the slowest pages at the rate of the campaign, between scenarios that differ in one thing (H1) |
| [0013](0013-the-warm-up.md) | The warm-up is 3 min, and what a CPU limit has to leave room for |
| [0014](0014-the-ci-of-the-services.md) | The CI of the services: the stages of their Dockerfile check, the workflow only reads, and one check sums it up |
| [0015](0015-what-blocks-a-pull-request.md) | What blocks a pull request: what only it can change; and the images, built once to be tried and scanned |
| [0016](0016-the-manifests-without-a-cluster.md) | The manifests without a cluster: one image with the tools, the schemas of what is installed, and exceptions that have to be found |
| [0017](0017-three-machines-in-aks.md) | Three machines in AKS, two for the shop and one for everything else, and what each tool reserves for it to fit |
| [0018](0018-terraform-by-what-lives-together.md) | Terraform: a folder for what lives and dies together, GitHub without a password, and no plan in the pull requests |
| [0019](0019-the-questions-of-a-session.md) | The questions of a session in Azure, and what a «no» decides, are written before asking |
| [0020](0020-the-job-that-gets-into-azure.md) | One job of GitHub gets into Azure, by hand, with no code of others, and shows a summary instead of the plan |
| [0021](0021-a-session-with-the-clock-on.md) | A session with the clock on applies only the plan that was checked, and a net destroys it at its limit |
| [0022](0022-the-time-of-the-admission.md) | The time of the admission of a pod comes from Kyverno and istiod (H4b) |
| [0023](0023-what-a-signature-says.md) | A signature says that the CD of main built, tried and scanned that digest; and in B and D only that runs |
| [0024](0024-the-images-reach-git-by-a-pull-request.md) | The digests that the CD publishes reach git by a pull request of the CD |
| [0025](0025-the-scenarios-run-the-images-of-the-registry.md) | The scenarios of kind run the images of the registry, B and D ask for their signature, and Kyverno's time is counted per pod (H4b) |
| [0026](0026-the-public-entrance.md) | The public entrance is a Gateway of Istio in front of the scenario that plays production, C; and TLS ends there |
| [0027](0027-aks-reads-the-registry-of-github.md) | AKS runs the images of the registry of GitHub, as kind does; the registry of Azure goes |
| [0028](0028-the-pull-request-of-the-digests.md) | The pull request of the digests: opened by every CD that signs, on one branch, and its CI approved by the author |
| [0029](0029-the-cd-with-the-cluster.md) | The CD with the cluster: the staging by hand, a production only when it is asked for, and the signature measured as it is |
| [0030](0030-the-staging-and-the-way-into-the-cluster.md) | The staging is B, asked of Argo CD by a job that gets into the cluster with the pass of Azure; and the entrance of AKS only with a production |
| [0031](0031-the-pipeline-that-creates-and-destroys.md) | The pipeline of the infrastructure creates and destroys: the author approves the summary, and only that plan is applied |
| [0032](0032-the-analysis-of-the-campaign.md) | The analysis of the campaign: TOST by round for H1, exact Mann-Whitney not paired with Holm for the others, H4b with no p, the round as a block, and infinity for a number worse than any |
| [0033](0033-the-pipeline-of-the-experiment.md) | The pipeline of the experiment: a job for each round, approved, with what was measured kept in the storage of the state (superseded by 0036) |
| [0034](0034-the-demo-of-the-autoscaler.md) | The demo of the autoscaler: on frontend of D, by the CPU of its app, with metrics-server at rest in kind only, and out of the campaign |
| [0035](0035-a-ci-of-actions.md) | A CI of actions, with no scripts inside: the stages decide, and the workflow only calls them |
| [0036](0036-the-campaign-in-two-scripts.md) | The campaign in two scripts, and its pipeline with what Microsoft and GitHub already have |
| [0037](0037-the-analysis-with-scipy.md) | The analysis in one script, with the tests of scipy: how much, by the median and the range, and the two factors by the quotients of each round |
| [0038](0038-the-tools-check-and-sign.md) | The CI and the CD call each tool, without scripts of our own in between; what nobody checks now |
| [0039](0039-azure-with-terraform-and-a-few-commands.md) | Azure with Terraform, two short workflows and one script; what is lost |
| [0040](0040-production-is-a-scenario-of-its-own.md) | Production is a scenario of its own, with every measure in use |
| [0041](0041-the-faults-in-two-short-scripts.md) | The faults in two short scripts, that only check what gives a run its value |
| [0042](0042-a-ci-without-a-cache-of-what-is-compiled.md) | A CI without a cache of what is compiled, and with the commands of the READMEs in place of the actions of Docker and of `reviewdog` |
| [0043](0043-the-rate-and-the-limits-of-the-campaign.md) | The rate of the campaign, 48 page loads a second, and the requests and limits of B and D |
| [0044](0044-an-image-is-signed-once.md) | An image is signed once, and the copies of others have a folder of their own |

## Template

```markdown
# NNNN. Title

- Status: Proposed | Accepted | Superseded by NNNN
- Date: YYYY-MM-DD

## Context

## Decision

## Consequences
```
