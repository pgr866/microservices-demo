# Observabilidad: Prometheus y Grafana

*[English](README.md)*

Cómo se mide el experimento. **Ningún servicio de la tienda mide nada: todo lo miden herramientas desde fuera,** igual en los 4 escenarios. Prometheus lee esos números cada 15 s, las reglas de esta carpeta los convierten en los que necesita cada hipótesis, Grafana los dibuja, y un script los saca a CSV antes de que se destruya el clúster.

| Archivo | Qué es |
|---|---|
| [`monitors.yaml`](monitors.yaml) | A quién más lee Prometheus, además de lo que ya hace su chart |
| [`rules.yaml`](rules.yaml) | Las consultas del experimento |
| [`dashboards/`](dashboards) | Los cuatro paneles de Grafana |
| [`export.py`](export.py) | Los resultados, a CSV |
| [`kustomization.yaml`](kustomization.yaml) | Junta los tres primeros. Lo aplica Argo CD |

Prometheus y Grafana vienen de un chart de Helm con todo, `kube-prometheus-stack`, con los ajustes de [`values/prometheus-values.yaml`](../values/prometheus-values.yaml).

## Cómo funciona

- **Prometheus:** una base de datos que recoge y guarda medidas como **series en el tiempo**. Las pide él cada 15 s (*scrape*) a cada herramienta que las publica.
- **Serie:** un número en el tiempo con sus etiquetas (por ejemplo, los errores 503 de `frontend` en B). Cada combinación es una serie, y ocupa memoria.
- **Contador:** peticiones desde que arrancó; solo sube. Su **tasa** es cuánto subió por segundo en el último minuto.
- **Histograma:** cuántas peticiones tardaron menos de 25 ms, de 50… De ahí sale el **p95:** el tiempo por debajo del cual queda el 95 % de las páginas.
- ***Recording rule*:** una fórmula con nombre que Prometheus calcula cada 15 s y guarda. Así los paneles y el CSV leen el resultado ya calculado, en vez de llevar cada uno su copia de la fórmula.
- **ServiceMonitor y PodMonitor:** objetos que dicen a Prometheus de qué pods recoger medidas y por qué puerto.
- ***Remote write*:** al revés, el programa envía sus números. Lo usa k6, porque su pod se borra al acabar y lo último se perdería.
- **Grafana:** dibuja lo que lee de Prometheus. No guarda nada.

## Quién da cada número

| Quién | Qué | Para |
|---|---|---|
| **cAdvisor,** dentro del kubelet de cada nodo | La CPU y la memoria de cada contenedor, cuánto lo frena su límite y cuánto espera por una CPU | H1, H3 |
| **kube-state-metrics** | Cuándo se creó cada pod y cuándo estuvo listo | H4a |
| **El proxy de Istio** de cada pod | Llamadas entre servicios, fallos, latencia, y las réplicas que sacó el circuit breaker | H4c |
| **Kyverno e istiod** | Cuánto tardan con cada pod nuevo | H4b |
| **Cilium** | Los paquetes que tiró una NetworkPolicy: quién paró al intruso | H2 |
| **k6** | Lo que vio el usuario: cuánto tarda cada página y si falla | H1, H3, H4 |

### Las consultas

| Reglas | Qué dan |
|---|---|
| `namespace_service:istio_requests…`, `…istio_request_duration…` | Llamadas, fallos y latencia de cada servicio |
| `namespace_role:k6_…` | Ritmo, fallos y latencia de la carga y del testigo, y lo que k6 tenía que enviar y no envió |
| `namespace_pod_container:…` | CPU, memoria, throttling y espera por la CPU de cada contenedor |
| `namespace_deployment_pod:time_to_ready:seconds` | Segundos hasta que un pod nuevo está listo |
| `kyverno:pod_admission…`, `istiod:sidecar_injection…` | Lo que tarda la admisión de un pod nuevo |
| `namespace_service:outlier_ejections_…` | Réplicas que sacó el circuit breaker |
| `node_direction:cilium_drops…` | Paquetes que tiró una NetworkPolicy |

**Tres métricas son propias.** No son datos nuevos, sino cálculos sobre los de arriba:

- **Tiempo hasta que el pod nuevo está listo** = cuándo quedó listo − cuándo se creó ([ADR 0002](../docs/adr/0002-metric-time-to-ready.md)).
- **Cuánto frena el límite de CPU** = periodos de 100 ms frenados / periodos totales del último minuto ([ADR 0003](../docs/adr/0003-metric-throttled-periods.md)).
- **Réplicas expulsadas por el circuit breaker** = el máximo de lo que dicen los proxies que llaman al servicio. Cada uno tiene su propio circuit breaker: si dos expulsan la misma réplica, el máximo es 1 ([ADR 0004](../docs/adr/0004-metric-circuit-breaker-ejections.md)).

## Mirarlo

Las dos páginas se abren con `kubectl port-forward`, que solo puede usar quien ya tiene acceso al clúster. Por eso no piden contraseña. Cada orden ocupa su terminal; Ctrl+C la cierra.

Para tener algo que mirar, un escenario con carga (~9 min, con un pod-kill a los 5):

```sh
python3 argocd/scenario.py up boutique-d
FAULT=chaos/e2-pod-kill.yaml k6/run.sh boutique-d d-1
```

### Grafana

```sh
kubectl port-forward -n monitoring svc/kube-prometheus-stack-grafana 3000:80
```

En <http://localhost:3000/dashboards>. Arriba a la izquierda, *Scenario* elige el escenario, o varios para compararlos; arriba a la derecha, el tiempo que se ve (en UTC: una hora menos que en España en invierno). La *i* de cada panel dice qué enseña.

| Panel | Para qué | Dónde mirar |
|---|---|---|
| [Recovery (MTTR)](http://localhost:3000/d/boutique-mttr) | Un pod-kill | *Seconds from creation to ready*: lo que tardó el pod nuevo. *Failed page loads of the witness*: lo que notó el usuario |
| [Witness user](http://localhost:3000/d/boutique-witness) | Lo que vio el testigo | *Page loads per second* ronda 10; si baja, algo le falla. *Iterations that k6 dropped* tiene que ser 0 |
| [Scenario](http://localhost:3000/d/boutique-scenario) | Los servicios y los contenedores | *Share of failed calls*: qué servicio falla. *Periods throttled by the CPU limit*: a quién frena su límite. *Replicas ejected by the circuit breaker* |
| [Isolation (E3)](http://localhost:3000/d/boutique-isolation) | El vecino ruidoso y el intruso | *The apps, waiting for CPU*: quién sufre al vecino. *Packets dropped by a NetworkPolicy*: la firma del «no» al intruso |

**Es solo de lectura.** Los paneles son ficheros JSON en git: Kustomize los guarda en un ConfigMap, Grafana lo monta y lo lee cada 30 s. Un panel se cambia en git, y aparece sin reiniciar nada.

### Prometheus

```sh
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090:9090
```

- **<http://localhost:9090/query>:** una consulta, y *Execute*. *Table* da el valor de ahora, y *Graph*, la evolución.
- **<http://localhost:9090/targets>:** a quién lee, y si puede. **Es lo primero que hay que mirar si algo sale vacío:** todo tiene que estar `UP`.
- **<http://localhost:9090/rules>:** las consultas del experimento, y si alguna falla.

Para probar:

```promql
namespace_role:k6_request_duration_milliseconds:p95_rate1m
topk(3, namespace_pod_container:cpu_throttled_periods:ratio_rate1m{namespace="boutique-d"})
namespace_deployment_pod:time_to_ready:seconds{deployment="productcatalogservice"}
namespace_service:outlier_ejections_active:max{service="productcatalogservice"}
prometheus_tsdb_head_series
```

Por orden: el p95 de la carga y del testigo; los tres contenedores a los que más frena su límite; lo que tardó en estar listo cada pod del catálogo; cuántas de sus réplicas están expulsadas; y cuántas series guarda Prometheus (~2.500 con un escenario).

## Decisiones

- **Solo se guarda lo que algo lee.** Cada fuente tiene su lista de métricas: de ~23.200 series a ~2.500. Sin eso, Prometheus se quedaba sin memoria, porque la campaña despliega un escenario en cada ejecución y las series de un pod borrado siguen 2-3 h. **Una consulta nueva necesita su métrica en esa lista,** o sale vacía, sin ningún error (fallo 33).
- **Lectura cada 15 s, tasas sobre 1 min.** Basta: un contador no pierde nada entre lecturas, y los tiempos de recuperación salen de marcas de tiempo.
- **Disco temporal** (7 días o 2 GB). Se borra con el pod, así que la campaña saca cada ejecución a CSV al acabar, con [`export.py`](export.py).
- **`allow-prometheus`, en B y D.** El bloqueo total de la red también frenaba a Prometheus. Una NetworkPolicy le abre solo el puerto de métricas de los proxies.
- **H4b no sale del API server:** en AKS son dos copias, y Prometheus mezclaría sus contadores (fallo 59). Por eso lo miden Kyverno e istiod ([ADR 0022](../docs/adr/0022-the-time-of-the-admission.md)).
- **Sin lo que no se usa:** ni los ~30 paneles del chart (saldrían vacíos), ni alertas, ni plugins.

## Trampas de las consultas

- **Vacío no es cero.** Una consulta sin datos no da error, así que no distingue «no pasó nada» de «no se mide». Por eso las reglas dan 0 si no pasó nada.
- **`rate()` no ve los errores de un fallo corto.** Compara cada lectura con la anterior, y la cuenta de errores 503 empieza a existir con el primero: no tiene anterior. Por eso se resta lo de ahora menos lo de hace 1 min, y 0 si entonces no existía (fallo 34).
- **Primero la tasa de cada réplica, después la suma.** Dos réplicas con 5.000 llamadas cada una suman 10.000; si muere una, la suma baja a 5.000, `rate()` cree que la cuenta ha vuelto a 0 y toma esas 5.000 como llamadas nuevas.
- **Lo último aún no ha llegado.** El kubelet entrega con hasta 23 s de retraso y k6 envía cada 5 s, así que sus reglas miran 30 y 15 s atrás.
- **El p95 de Istio es aproximado,** porque sale de los umbrales de su histograma. El exacto es el de k6.

De dónde sale cada consulta, y cómo se probó, en la [nota](../docs/notes/observability.md).
