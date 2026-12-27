# 0038. The CI and the CD call each tool, without scripts of our own in between

- Status: Accepted. Changes how [0015](0015-what-blocks-a-pull-request.md), [0016](0016-the-manifests-without-a-cluster.md), [0023](0023-what-a-signature-says.md), [0024](0024-the-images-reach-git-by-a-pull-request.md), [0025](0025-the-scenarios-run-the-images-of-the-registry.md) and [0028](0028-the-pull-request-of-the-digests.md) are done, and drops the lists of who may do what, and the pretended Azure, of [0019](0019-the-questions-of-a-session.md), [0020](0020-the-job-that-gets-into-azure.md), [0021](0021-a-session-with-the-clock-on.md), [0030](0030-the-staging-and-the-way-into-the-cluster.md) and [0031](0031-the-pipeline-that-creates-and-destroys.md). What blocks, what a signature says and who approves don't change
- Date: 2026-12-27

## Context

`ci/` had 3,966 lines: 28 checks in one script of 2,233, four scripts for the CD, the checks of those scripts, and those of the scripts of `azure/` and `terraform/`, against an Azure, a GitHub and a Terraform that weren't there. The author has to defend it, and asked for what isn't needed to go. Looked at what they had found, in the 134 runs of the CI on GitHub until that day: 23 red, of which 18 were branches broken on purpose, 4 were downloads that failed, and 1 was a real finding, a notice of style in a shell script.

Most of the script asked a tool, read its answer and compared it with a list of ours. The tools already end with 1 when something is wrong.

## Decision

**The checks of the platform are one short shell script,** [`ci/check.sh`](../../ci/check.sh), that calls each tool and stops at the first that says no: Kustomize, Helm, kubeconform, kube-linter, Kyverno, promtool, Terraform, k6, actionlint, shellcheck and ruff. What is ours in it is the list of what each scenario has and no other has, because no tool knows the experiment.

**The kinds that aren't of Kubernetes come from a public catalog** of schemas, by its commit, and not from the chart of each tool.

**`kube-linter` leaves out by name what is done on purpose:** the limits, in the scenarios without the security factor, and the way of spreading the replicas.

**The CD is one shell script too,** [`ci/publish.sh`](../../ci/publish.sh): push, copy, scan ([`ci/scan.sh`](../../ci/scan.sh), the same as in the CI), sign, attach the list of what each image carries, and write the component. `set -e` is what makes it all or none: the signature comes after the scan of the fourteen.

**The pull request is opened by an action,** `peter-evans/create-pull-request`, fixed by its SHA, in the job that can't sign. The component goes from one job to the other as an output.

**`cartservice` carries the list of its libraries,** in its image, and Trivy reads it like any other. Until now the list was taken from the build and given to Trivy apart.

**Whether D and the noisy neighbor fit in AKS is a sum of the same script:** in the fullest machine of the shop, what Azure puts in ([`ci/capacity.toml`](../../ci/capacity.toml)), our two agents, a pod of each pair with its proxy, and the neighbor. It is the machine where only 40m are left. That of the tools has 151m, and only changes with a tool; the scheduler says it, and the questions of a session.

**The pretended Azure goes,** with the seven simulations that ran the scripts of `azure/` and `terraform/` against it: some 1,400 lines. They found mistakes while those scripts were written, and since then only what was put there on purpose. And the two times that the real Azure answered something else, the pretended one had the same mistake as the script.

## What nobody checks now

Each of these was seen by the version before, and none had ever stopped a pull request but on purpose:

- **Who may write, or ask for the paper that signs or that gets into Azure.** It stays in the workflows, in sight. What stops a mistake is what always did: the environment `azure` and its approval, Azure and Kyverno, which believe only `main`, and the author, who reads the pull request.
- **That a job is in the `needs` of the last check, or a service of `src/` in the matrix.** The workflow says it in a comment.
- **That a value of `values/` is one that its chart has.** Helm takes a misspelled one without a word.
- **That an application of Argo CD stays within its project, and that a chart gives the same twice** (fault 45). Argo CD says both, in the cluster.
- **That Prometheus keeps what a panel reads** (fault 33), and that the autoscaler of the demo fits in the quota.
- **That each image of B and D is signed.** Kyverno says it, by not letting it in.
- **The scripts of `azure/` and `terraform/`,** but for a mistake of syntax. A new one would show during a session, with the machines on, at 0.40 € an hour. Creating and destroying from GitHub, and the staging, have only been run against the pretended Azure and in kind: the second session is the first time.
- **That what is in the machine of the tools fits,** nor the staging next to the production: 1,749 of 1,900m and 1,250 of 1,900m, the last time that they were added up, on 27 December 2026.
- **That a new resource of Terraform is in `ci/terraform.toml`.** The plan of the session says it, before anything is created. And that every file of `kustomize/` is in some `kustomization.yaml`.
- **That Kubernetes and Argo CD have the same version in kind and in Terraform.** A comment next to that of Argo CD says so.
- **The known mistakes of Terraform** that `trivy config` looks for: it found five, all of them decided.

## Consequences

- `ci/` goes from 3,966 lines to about 415, and of them some 200 are the shell of the CI and the CD, which is what has to be read to defend them.
- **Broken on purpose, 20 things, and all of them noticed:** a field misspelled in Kubernetes and in Istio, a scenario without its factor, a service without limits, a policy that warns, that lets in without Kyverno or that accepts everything, a rule of Prometheus, a machine that Azure doesn't allow, a plan, a script of each language, a workflow, an action by its tag, a number of an account, a service or an agent that reserves 50m more, a neighbor that doesn't say what it reserves, and a project of Argo CD that Terraform doesn't find.
- **The CD was tried whole against a registry of this computer,** with a key of test: the fourteen images pushed, scanned, signed and with their list in 51 s; and with one bad image among them, none signed, and the component as it was. The signature without a key and the pull request, only `main` says.
- `check.sh` takes 16 s on the computer of the author.
