# Scenario A

*[Español](README.es.md)*

The shop with neither factor, in the namespace `boutique-a`. It is the base that the others are compared with.

| File | What it is |
|---|---|
| [`kustomization.yaml`](kustomization.yaml) | The [base](../../base/README.md), with [`mesh`](../../components/mesh/README.md) and [`chaos`](../../components/chaos/README.md) |
| [`namespace.yaml`](namespace.yaml) | Its namespace. Deleting it deletes everything inside |
