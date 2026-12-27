# 0016. The manifests, checked without a cluster

- Status: Accepted; since [0038](0038-the-tools-check-and-sign.md) it is a short script that calls each tool (`ci/check.sh`): the schemas come from a public catalog, and `kube-linter` leaves out by name what is done on purpose
- Date: 2026-12-04

## Context

Two workflows inherited from Google checked the manifests: one that they render, and Kubevious, which only saw the base, and not the six scenarios. Both used the `kubectl` and the Kustomize of the machine of GitHub, which aren't ours and change by themselves, and ran only when their files changed.

Looked at:

| Tool | What was found |
|---|---|
| Kubevious | It takes a folder with a `kustomization.yaml` and nothing else. A Service with a port where nobody listens is fine for it. Its last version is of March 2025 |
| `kubeconform` | Every field of every object. It only knows the kinds of Kubernetes: the others, from their schemas |
| `kube-linter` | Bad practices, and references to what isn't there. It marks what is done on purpose: no limits in A and C, no anti-affinity in C and D |
| `trivy config` | The same as `kube-linter` in the Jobs and the pods of the experiment, and two things that don't apply |
| The command line of Kyverno | The policies that are installed, over the pods of each scenario |
| `istioctl analyze` | Deadlines badly written, which the schemas don't see. The API server refuses them too, and it is 300 MB more |

## Decision

**One image with every tool, by its digest** (`ci/Dockerfile`), and one script with the checks (`ci/checks.py`). The workflow only runs it.

**`kubeconform` with the schemas of the versions that are installed,** made from the definitions that the charts bring. No kind is skipped, and the number of objects has to match.

**`kube-linter` with what it has to find, and no exceptions** (`ci/kube-linter.toml`): how many of each thing in each scenario, and why. One more fails, and one less too.

**The policies of Kyverno over each scenario,** with a bad pod that the three have to refuse.

**Kubevious goes, and `trivy config` isn't used** for the manifests. It will be for Terraform.

**A chart that can't be downloaded blocks,** after three attempts and saying so. The charts stay in the cache by their version, so it can only happen to whoever changes one.

## Consequences

- A new bad practice in a scenario blocks until it is fixed or written down with its reason.
- What Kubevious did on paper, ports and references, went to `check_render.py` and to `kube-linter`, for the six scenarios. Since 2026-12-22 the first is a list of seven lines, now in `ci/check.sh`: `kube-linter` and Kyverno already noticed most of the rest, and a wrong port only shows in the test of the shop.
- The version of each tool is changed by hand, with what it follows: `kubectl` the cluster, Helm Argo CD, and the command line of Kyverno, Kyverno.
- The rules that a schema can't write, Pod Security, the quota and everything that happens at run time are still for `kind`.
