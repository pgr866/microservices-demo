# The scenarios

*[Español](README.es.md)*

One folder for each shop that can be deployed. Each one takes the [base](../base/README.md) and the [components](../components/README.md) that it says, and creates its namespace. How to deploy one: [`argocd/`](../../argocd/README.md#a-scenario).

| Folder | What it is |
|---|---|
| [`a/`](a/README.md) | Scenario A: neither factor |
| [`b/`](b/README.md) | Scenario B: the security factor |
| [`c/`](c/README.md) | Scenario C: the resilience factor |
| [`d/`](d/README.md) | Scenario D: both factors |
| [`a0/`](a0/README.md) | A without the mesh. Only for the performance test (E1): it says what the mesh itself costs |
| [`c-prime/`](c-prime/README.md) | C without the circuit breaker. Only for the gray failure (E2b): it says what the circuit breaker gives |
| [`production/`](production/README.md) | Every measure in use at once. It is never measured |
| [`staging/`](staging/README.md) | Where the CD tries its new images. It is never measured |
