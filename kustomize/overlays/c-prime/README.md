# The variant C′

*[Español](README.es.md)*

C without the circuit breaker. Only for the gray failure (E2b): it says what the circuit breaker gives. In the namespace `boutique-c-prime`.

| File | What it is |
|---|---|
| [`kustomization.yaml`](kustomization.yaml) | The [base](../../base/README.md), with [`mesh`](../../components/mesh/README.md), [`chaos`](../../components/chaos/README.md) and [`resilience`](../../components/resilience/README.md). And the circuit breaker, deleted |
| [`namespace.yaml`](namespace.yaml) | Its namespace. Deleting it deletes everything inside |
