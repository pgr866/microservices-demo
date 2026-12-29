# Los componentes

*[English](README.md)*

Conjuntos de cambios que un overlay coge sobre la base. Ninguno se despliega solo ([cómo se juntan las piezas](../README.es.md#cómo-se-juntan-las-piezas)).

| Carpeta | Qué es |
|---|---|
| [`images-ghcr/`](images-ghcr/README.es.md) | Las imágenes que firmó el CD. Lo coge la base |
| [`mesh/`](mesh/README.es.md) | El proxy de Istio en cada pod. Igual en A, B, C y D |
| [`chaos/`](chaos/README.es.md) | El permiso para que actúe Chaos Mesh. Igual en A, B, C y D |
| [`security/`](security/README.es.md) | El factor de seguridad: B y D |
| [`resilience/`](resilience/README.es.md) | El factor de resiliencia: C y D |
