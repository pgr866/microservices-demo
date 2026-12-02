# Remove the public exposure of the frontend

The base has a `Service` named `frontend-external`, of type `LoadBalancer`: in AKS it gets a public IP and exposes `frontend` by plain HTTP, outside the Gateway; in kind it never gets an address, and Argo CD, which waits for it, never gives the scenario as healthy (fault 43 of the [fault catalog](../../../docs/fault-catalog.md)). This component deletes it.

The six overlays include it: nothing in the experiment comes in from outside (k6 runs in the cluster, and goes to the ClusterIP of `frontend`), and once the Gateway exists (Task 10) it will be the only way in.

```yaml
components:
- ../../components/non-public-frontend
```

[`tests/non-public-frontend`](../../tests/non-public-frontend/kustomization.yaml) renders it with the base on each pull request: if the base no longer had that `Service`, the delete patch would find nothing to delete and the render would fail.
