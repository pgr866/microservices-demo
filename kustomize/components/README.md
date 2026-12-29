# The components

*[Español](README.es.md)*

Sets of changes that an overlay takes over the base. None is deployed on its own ([how the pieces compose](../README.md#how-the-pieces-compose)).

| Folder | What it is |
|---|---|
| [`images-ghcr/`](images-ghcr/README.md) | The images that the CD signed. The base takes it |
| [`mesh/`](mesh/README.md) | The proxy of Istio in each pod. In A, B, C and D alike |
| [`chaos/`](chaos/README.md) | The permission for Chaos Mesh to act. In A, B, C and D alike |
| [`security/`](security/README.md) | The security factor: B and D |
| [`resilience/`](resilience/README.md) | The resilience factor: C and D |
