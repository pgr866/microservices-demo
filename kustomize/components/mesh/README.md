# The mesh

*[Español](README.es.md)*

What Istio adds to the four scenarios, the same in all of them, so that its cost doesn't mix with that of a factor. Only the variant A0 goes without it.

| File | What it is |
|---|---|
| [`kustomization.yaml`](kustomization.yaml) | Labels the namespace, so that every new pod gets its proxy |
| [`timeout-catalog.yaml`](timeout-catalog.yaml) | 1 s for each call to the catalog. The proxy gives up before `frontend` does, and so the circuit breaker can count the failure |

What holds for the whole mesh is in [`values/istiod-values.yaml`](../../../values/istiod-values.yaml).
