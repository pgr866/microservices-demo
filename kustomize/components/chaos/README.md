# The permission for the faults

*[Español](README.es.md)*

Lets Chaos Mesh act in a scenario. It changes nothing by itself.

| File | What it is |
|---|---|
| [`kustomization.yaml`](kustomization.yaml) | Adds an annotation to the namespace. Without it, a fault picks no pod and does nothing, and nothing says so (fault 39) |
