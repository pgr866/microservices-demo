# Las imágenes

*[English](README.md)*

Qué imagen exacta corre cada servicio, la misma en todos los escenarios, en kind y en AKS.

| Archivo | Qué es |
|---|---|
| [`kustomization.yaml`](kustomization.yaml) | Las diez imágenes en el registro de GitHub y nuestra copia de Redis, cada una por su digest, la huella de una imagen exacta |

Nadie lo escribe a mano: lo hace [`ci/publish.sh`](../../../ci/publish.sh), después de firmar las imágenes, en la pull request del CD ([`ci/`](../../../ci/README.es.md#las-imágenes)).
