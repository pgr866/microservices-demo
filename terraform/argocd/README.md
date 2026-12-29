# Argo CD in AKS

*[Español](README.es.md)*

Installs Argo CD in the cluster of AKS and gives it the three files of [`argocd/`](../../argocd/README.md). It brings the rest from git.

| File | What it is |
|---|---|
| [`main.tf`](main.tf) | Argo CD, and what it is given: the revision to deploy, and that it is AKS |
| [`objects/`](objects/README.md) | The chart with which Terraform applies those files |
| [`versions.tf`](versions.tf) | The versions, and where the state is kept |
| [`.terraform.lock.hcl`](.terraform.lock.hcl) | The exact version of the provider and its fingerprint. Terraform writes it |
