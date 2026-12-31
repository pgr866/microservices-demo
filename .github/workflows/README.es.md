# Los workflows de GitHub Actions

*[English](README.md)*

**GitHub Actions** es el sistema de CI de GitHub. Un **workflow** es un fichero de esta carpeta que dice cuándo corre y qué **jobs** tiene. Un job es una lista de pasos que corre en una máquina nueva de GitHub, y una **action**, código de otros que un paso reutiliza.

| Workflow | Cuándo | Qué hace | Tarda |
|---|---|---|---|
| [`ci.yaml`](ci.yaml) | En cada pull request y en `main` | Comprueba todo, y decide si se puede fusionar | 3-4 min |
| [`cd.yaml`](cd.yaml) | Al fusionar en `main` algo que entra en una imagen | Construye, prueba, analiza y firma las imágenes, y abre la pull request con sus digests ([más](../../ci/README.es.md#las-imágenes)) | ~6 min |
| [`staging.yaml`](staging.yaml) | A mano, en una sesión de Azure | Prueba esa pull request en el clúster de AKS ([más](../../ci/README.es.md#el-staging)) | ~3 min |
| [`infra.yaml`](infra.yaml) | A mano | Crea y destruye el clúster y Argo CD en Azure ([más](../../terraform/README.es.md)) | ~10 min |
| [`experiment.yaml`](experiment.yaml) | A mano, en una sesión de Azure | Una sesión de la campaña en AKS, un job para cada ronda ([más](../../campaign/README.es.md#desde-github)) | ~3 h 35 min la ronda |

## Verlos y lanzarlos

En la página de [Actions](https://github.com/pgr866/microservices-demo/actions): a la izquierda se elige el workflow; al entrar en una ejecución, cada job y su log. **Los que entran en Azure esperan ahí a que el autor los apruebe** (*Review deployments*). Lo mismo desde el terminal:

```sh
gh run list -R pgr866/microservices-demo -L 10               # las últimas ejecuciones, y cómo acabaron
gh run watch -R pgr866/microservices-demo                    # sigue una que está en marcha
gh run view -R pgr866/microservices-demo --log-failed        # el log de lo que falló
gh workflow run infra.yaml -R pgr866/microservices-demo      # lanza uno a mano; infra, sin más, solo planea
```

`-R` hace falta porque el repositorio es un fork, y `gh` apunta por defecto al de Google.

## El CI

Cuatro clases de job, y uno que los resume:

- **Los diez servicios,** en paralelo: una **matriz**, un job escrito una vez y ejecutado con valores distintos. Cinco lenguajes sin cinco pipelines, porque cada servicio tiene un `Dockerfile.dev` con las mismas etapas ([la nota](../../docs/notes/ci.md)).
- **`shop`** construye las diez imágenes una sola vez, prueba la tienda entera con ellas ([`e2e/`](../../e2e/README.es.md)) y las analiza: lo probado es lo analizado.
- **`platform`** comprueba, sin clúster y sin cuenta, lo que se despliega y lo que se crea en Azure ([`ci/`](../../ci/README.es.md)).
- **`analysis`** comprueba que el análisis de la campaña sigue diciendo lo mismo ([`analysis/`](../../analysis/README.es.md)).
- **`ci`** es el **check obligatorio:** sin él, GitHub no deja fusionar. Solo pasa si los demás acabaron bien.

| Bloquea | Informa |
|---|---|
| Un test que falla, que no corra ninguno, no compilar | El linter y el formato |
| La cobertura por debajo de su mínimo | Las vulnerabilidades del código Go (`govulncheck`) |
| Una carrera de datos (Go): dos goroutines que usan la misma memoria a la vez | Las vulnerabilidades de las imágenes (Trivy) |
| Las pruebas de la tienda, todo `platform` y `analysis` | |

**Tres decisiones:**

- **`ci` corre siempre** (`if: always()`). Sin eso se saltaría cuando falla un job, y GitHub da por bueno un check saltado: con 8 servicios en rojo, se habría podido fusionar.
- **Sin filtro de rutas:** un check obligatorio que no llega a correr deja la pull request esperando para siempre.
- **Sin caché de lo que se compila:** ahorraba alrededor de un minuto, y necesitaba dos actions difíciles de explicar.

## La seguridad

- **Ninguna contraseña de ninguna nube.** GitHub firma quién es cada job, y Azure y el registro se fían de eso ([cómo](../../terraform/README.es.md#github-entra-sin-contraseña)).
- **Las actions, fijadas por el SHA de su commit** y no por una etiqueta como `v7`: una etiqueta se puede mover a otro código, que correría con los permisos del job.
- **Cada job tiene los permisos justos.** Solo leen el repositorio, menos los dos de `cd.yaml` y los que entran en Azure, y cada uno dice al lado qué puede hacer y por qué.
- **Quien firma no convive con código de otros:** en ese job solo está `actions/checkout`. Quien escribe en el repositorio es otro job.
- **El entorno `azure`** exige la aprobación del autor y solo admite `main`.
