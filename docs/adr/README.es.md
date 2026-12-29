# Registros de decisiones de arquitectura

*[English](README.md)*

Cada decisión que da forma al experimento o a la plataforma tiene aquí un registro corto (ADR, por sus siglas en inglés): su contexto, qué se decidió y qué se sigue de ello. Los archivos van numerados por orden (`NNNN-title.md`). Una decisión que cambia no se reescribe: un registro nuevo la sustituye, y el viejo dice `Superseded by NNNN` (sustituido por NNNN).

| ADR | Decisión |
|---|---|
| [0001](0001-kubernetes-and-cilium-versions.md) | Las versiones de Kubernetes y Cilium siguen a AKS |
| [0002](0002-metric-time-to-ready.md) | Métrica propia: el tiempo desde que se crea un pod hasta que está listo (H4a, H4b) |
| [0003](0003-metric-throttled-periods.md) | Métrica propia: la parte de los periodos frenados por el límite de CPU (H1, H3) |
| [0004](0004-metric-circuit-breaker-ejections.md) | Métrica propia: las réplicas expulsadas por el circuit breaker (H4c) |
| [0005](0005-metric-time-to-served-again.md) | El segundo tiempo de recuperación: hasta que el usuario es atendido como antes del fallo (H4) |
| [0006](0006-calibration-of-the-rate.md) | La tasa de la campaña: el 60 % de la saturación del escenario A, con un criterio fijado de antemano |
| [0007](0007-cost-of-a-gray-failure.md) | Lo que cuesta un fallo gris: las compras que fallan mientras dura, no un tiempo de recuperación (E2b, H4c) |
| [0008](0008-scenarios-deployed-on-request.md) | Argo CD mantiene solo las herramientas como dice git; un escenario, únicamente cuando una ejecución lo pide |
| [0009](0009-the-noisy-neighbor.md) | El vecino ruidoso de E3: reserva 200m, y entre escenarios solo cambia su límite (H3) |
| [0010](0010-cost-of-a-noisy-neighbor.md) | Lo que cuesta un vecino ruidoso: cuántas veces más lentas fueron las páginas más lentas mientras estuvo (H3) |
| [0011](0011-order-and-repetition-of-the-runs.md) | El orden de las ejecuciones de la campaña, y cuándo se repite una: nunca por su número |
| [0012](0012-what-e1-compares.md) | Lo que compara E1: las páginas más lentas a la tasa de la campaña, entre escenarios que difieren en una sola cosa (H1) |
| [0013](0013-the-warm-up.md) | El calentamiento es de 3 min, y para qué tiene que dejar hueco un límite de CPU |
| [0014](0014-the-ci-of-the-services.md) | El CI de los servicios: comprueban las etapas de su Dockerfile, el workflow solo lee, y un solo check lo resume |
| [0015](0015-what-blocks-a-pull-request.md) | Lo que bloquea una pull request: lo que solo ella puede cambiar; y las imágenes, construidas una vez para probarlas y analizarlas |
| [0016](0016-the-manifests-without-a-cluster.md) | Los manifiestos sin clúster: una imagen con las herramientas, los esquemas de lo que está instalado, y excepciones que tienen que encontrarse |
| [0017](0017-three-machines-in-aks.md) | Tres máquinas en AKS, dos para la tienda y una para todo lo demás, y lo que reserva cada herramienta para que quepa |
| [0018](0018-terraform-by-what-lives-together.md) | Terraform: una carpeta para lo que vive y muere junto, GitHub sin contraseña, y ningún plan en las pull requests |
| [0019](0019-the-questions-of-a-session.md) | Las preguntas de una sesión en Azure, y qué decide un «no», se escriben antes de preguntar |
| [0020](0020-the-job-that-gets-into-azure.md) | Un solo job de GitHub entra en Azure, a mano, sin código de otros, y enseña un resumen en vez del plan |
| [0021](0021-a-session-with-the-clock-on.md) | Una sesión con el reloj en marcha solo aplica el plan que se revisó, y una red la destruye al llegar a su límite |
| [0022](0022-the-time-of-the-admission.md) | El tiempo de la admisión de un pod sale de Kyverno y de istiod (H4b) |
| [0023](0023-what-a-signature-says.md) | Una firma dice que el CD de main construyó, probó y analizó ese digest; y en B y D solo corre eso |
| [0024](0024-the-images-reach-git-by-a-pull-request.md) | Los digests que publica el CD llegan a git por una pull request del CD |
| [0025](0025-the-scenarios-run-the-images-of-the-registry.md) | Los escenarios de kind corren las imágenes del registro, B y D piden su firma, y el tiempo de Kyverno se cuenta por pod (H4b) |
| [0026](0026-the-public-entrance.md) | La entrada pública es un Gateway de Istio delante del escenario que hace de producción, C; y el TLS termina ahí |
| [0027](0027-aks-reads-the-registry-of-github.md) | AKS corre las imágenes del registro de GitHub, como kind; el registro de Azure se va |
| [0028](0028-the-pull-request-of-the-digests.md) | La pull request de los digests: la abre cada CD que firma, en una sola rama, y su CI lo aprueba el autor |
| [0029](0029-the-cd-with-the-cluster.md) | El CD con el clúster: el staging a mano, una producción solo cuando se pide, y la firma medida tal cual |
| [0030](0030-the-staging-and-the-way-into-the-cluster.md) | El staging es B, y se lo pide a Argo CD un job que entra en el clúster con el pase de Azure; y la entrada de AKS, solo con una producción |
| [0031](0031-the-pipeline-that-creates-and-destroys.md) | El pipeline de la infraestructura crea y destruye: el autor aprueba el resumen, y solo se aplica ese plan |
| [0032](0032-the-analysis-of-the-campaign.md) | El análisis de la campaña: TOST por ronda para H1, Mann-Whitney exacto sin emparejar con Holm para las demás, H4b sin p, la ronda como bloque, e infinito para un número peor que cualquiera |
| [0033](0033-the-pipeline-of-the-experiment.md) | El pipeline del experimento: un job para cada ronda, aprobado, con lo medido guardado en el almacén del estado (sustituido por el 0036) |
| [0034](0034-the-demo-of-the-autoscaler.md) | La demo del autoescalador: sobre el frontend de D, por la CPU de su app, con metrics-server en reposo solo en kind, y fuera de la campaña |
| [0035](0035-a-ci-of-actions.md) | Un CI de actions, sin scripts dentro: deciden las etapas, y el workflow solo las llama |
| [0036](0036-the-campaign-in-two-scripts.md) | La campaña en dos scripts, y su pipeline con lo que Microsoft y GitHub ya tienen |
| [0037](0037-the-analysis-with-scipy.md) | El análisis en un solo script, con los tests de scipy: cuánto, por la mediana y el rango, y los dos factores por los cocientes de cada ronda |
| [0038](0038-the-tools-check-and-sign.md) | El CI y el CD llaman a cada herramienta, sin scripts propios en medio; qué es lo que ya no comprueba nadie |
| [0039](0039-azure-with-terraform-and-a-few-commands.md) | Azure con Terraform, dos workflows cortos y un script; qué se pierde |
| [0040](0040-production-is-a-scenario-of-its-own.md) | Producción es un escenario propio, con todas las medidas en uso |
| [0041](0041-the-faults-in-two-short-scripts.md) | Los fallos en dos scripts cortos, que solo comprueban lo que da valor a una ejecución |
| [0042](0042-a-ci-without-a-cache-of-what-is-compiled.md) | Un CI sin caché de lo que se compila, y con las órdenes de los README en lugar de las actions de Docker y de `reviewdog` |
| [0043](0043-the-rate-and-the-limits-of-the-campaign.md) | La tasa de la campaña, 48 páginas por segundo, y los requests y límites de B y D |
| [0044](0044-an-image-is-signed-once.md) | Cada imagen se firma una vez, y las copias de terceros tienen su propia carpeta |

## Plantilla

```markdown
# NNNN. Title

- Status: Proposed | Accepted | Superseded by NNNN
- Date: YYYY-MM-DD

## Context

## Decision

## Consequences
```
