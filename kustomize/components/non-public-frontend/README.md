# Remove the public exposure of the frontend

The base has a `Service` named `frontend-external`, of type `LoadBalancer`: in AKS it gets a public IP and exposes `frontend` by plain HTTP, outside the Gateway; in kind it never gets an address. This component deletes it.

The four scenarios will include it once the Gateway exists (Gateway API with TLS, Task 10), so that the only way in from outside is the Gateway:

```yaml
components:
- ../../components/non-public-frontend
```

[`tests/non-public-frontend`](../../tests/non-public-frontend/kustomization.yaml) renders it with the base on each pull request: if the base no longer had that `Service`, the delete patch would find nothing to delete and the render would fail.
