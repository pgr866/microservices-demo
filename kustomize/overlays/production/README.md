# Production

*[Español](README.es.md)*

Every measure of the project in use at once, in the namespace `boutique-production`: scenario D without Chaos Mesh, and with what only makes sense with real users. It is never measured. How to have it: [`argocd/`](../../../argocd/README.md#production).

| File | What it is |
|---|---|
| [`kustomization.yaml`](kustomization.yaml) | The base, the components `mesh`, `security` and `resilience`, and the files of here |
| [`namespace.yaml`](namespace.yaml) | Its namespace. Deleting it deletes everything inside |
| [`autoscaler.yaml`](autoscaler.yaml) | The autoscaler of `frontend`: from 2 to 4 pods, by the CPU of the app |
| [`circuit-breakers.yaml`](circuit-breakers.yaml) | A circuit breaker for every service, and not only for the catalog |
| [`reference-grant.yaml`](reference-grant.yaml) | Lets the [public entrance](../../../entrance/README.md), which is in another namespace, reach `frontend` |
