# The cluster

*[Español](README.es.md)*

What is created in each session and destroyed at its end: from the moment it exists, 0.40 € an hour. The steps: [`terraform/`](../README.md#a-session).

| File | What it is |
|---|---|
| [`main.tf`](main.tf) | The network, the cluster and its three machines |
| [`limits.tf`](limits.tf) | What this account can't have, so that the plan says no before Azure does |
| [`variables.tf`](variables.tf) | What can be changed: the region, the zone, the version of Kubernetes and the machines |
| [`versions.tf`](versions.tf) | The versions, and where the state is kept |
| [`.terraform.lock.hcl`](.terraform.lock.hcl) | The exact version of the provider and its fingerprint. Terraform writes it |
