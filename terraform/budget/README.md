# The warning of what is spent

*[Español](README.es.md)*

An email at 50 and at 80 % of the credit. It only warns, and 8 to 24 h late: what stops is the spending limit of the account.

| File | What it is |
|---|---|
| [`main.tf`](main.tf) | The budget and its emails |
| [`variables.tf`](variables.tf) | The credit, in euros, and from which day it counts |
| [`versions.tf`](versions.tf) | The versions, and where the state is kept |
| [`.terraform.lock.hcl`](.terraform.lock.hcl) | The exact version of the provider and its fingerprint. Terraform writes it |
