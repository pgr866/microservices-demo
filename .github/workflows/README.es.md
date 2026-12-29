# Los workflows de GitHub Actions

*[English](README.md)*

Solo leen el repositorio, menos los dos jobs de `cd.yaml` y los que entran en Azure, y cada uno dice al lado qué puede hacer y por qué. Aquí no se guarda ninguna contraseña de ninguna nube: GitHub firma quién es cada job, y Azure y el registro se fían de eso. Todas las actions están fijadas por su SHA.

- [ci.yaml](ci.yaml): en cada pull request y en `main`. Su último job, `ci`, es la comprobación que una pull request tiene que pasar, y espera a los demás:
  - **Los diez servicios,** un job para cada uno. Los tests, la cobertura y las carreras de datos (Go) bloquean; el linter, el formato y `govulncheck` solo avisan ([la nota](../../docs/notas/ci.md)).
  - **`shop`** construye las diez imágenes, prueba la tienda entera con ellas ([`e2e/`](../../e2e/README.es.md)) y las analiza con Trivy, que solo informa.
  - **`platform`** comprueba, sin clúster y sin cuenta, lo que se despliega y lo que se crea en Azure ([`ci/`](../../ci/README.es.md)).
  - **`analysis`** comprueba que el análisis de la campaña sigue diciendo lo mismo ([`analysis/`](../../analysis/README.es.md)).
- [cd.yaml](cd.yaml): cuando se fusiona en `main` algo que entra en una imagen. Construye, prueba, analiza y firma las imágenes, y abre la pull request con sus digests ([`ci/`](../../ci/README.es.md#las-imágenes)).
- [staging.yaml](staging.yaml): a mano, durante una sesión en Azure. Prueba esa pull request en el clúster de AKS ([`ci/`](../../ci/README.es.md#el-staging)).
- [infra.yaml](infra.yaml): a mano. Crea y destruye el clúster y Argo CD en Azure ([`terraform/`](../../terraform/README.es.md)).
- [experiment.yaml](experiment.yaml): a mano. Una sesión de la campaña en AKS, un job para cada ronda ([`campaign/`](../../campaign/README.es.md#desde-github)).

El autor aprueba cada job que entra en Azure, en la página de la ejecución.
