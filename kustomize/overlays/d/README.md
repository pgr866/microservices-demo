# Scenario D

*[Español](README.es.md)*

The shop with both factors, in the namespace `boutique-d`.

| File | What it is |
|---|---|
| [`kustomization.yaml`](kustomization.yaml) | The [base](../../base/README.md), with [`mesh`](../../components/mesh/README.md), [`chaos`](../../components/chaos/README.md), [`security`](../../components/security/README.md) and [`resilience`](../../components/resilience/README.md) |
| [`namespace.yaml`](namespace.yaml) | Its namespace. Deleting it deletes everything inside |
