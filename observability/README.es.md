# Observabilidad

*[English](README.md)*

Cómo se mide el experimento. Prometheus lee unos pocos números cada 15 s, las reglas de esta carpeta los convierten en los que necesita cada hipótesis, Grafana los dibuja, y un script los saca a CSV antes de que se destruya el clúster. Ningún servicio tiene una línea de código para esto, así que es igual en los cuatro escenarios. Prometheus y Grafana vienen de un chart ([`values/prometheus-values.yaml`](../values/prometheus-values.yaml)); por qué es así, en la [nota](../docs/notas/observability.md).

| Archivo | Qué es |
|---|---|
| [`monitors.yaml`](monitors.yaml) | A quién más lee Prometheus, además de lo que ya hace el chart |
| [`rules.yaml`](rules.yaml) | Las consultas del experimento |
| [`dashboards/`](dashboards/README.es.md) | Los cuatro paneles de Grafana |
| [`export.py`](export.py) | Los resultados, a CSV |
| [`kustomization.yaml`](kustomization.yaml) | Junta los tres primeros. Lo aplica Argo CD |

## Quién da cada número

| Quién | Qué |
|---|---|
| El kubelet de cada nodo | La CPU y la memoria de cada contenedor |
| kube-state-metrics | Cuándo se creó cada pod y cuándo estuvo listo |
| El proxy de Istio de cada pod | Llamadas, fallos, latencia, y las réplicas que sacó el circuit breaker |
| Kyverno e istiod | Cuánto tardan con cada pod nuevo |
| Cilium | Los paquetes que tiró una NetworkPolicy |
| k6 | Lo que vio el usuario. No se le lee: él manda sus números |

Solo se guardan las métricas que algo lee, con una lista para cada fuente. **Una consulta nueva necesita su métrica en esa lista,** o sale vacía, sin ningún error.

## Las consultas

| Reglas | Para |
|---|---|
| `namespace_service:istio_requests…`, `…istio_request_duration…` | Llamadas, fallos y latencia de cada servicio (H1, H4) |
| `namespace_role:k6_…` | Ritmo, fallos y latencia de la carga y del testigo; lo que k6 tenía que enviar y no envió (H1, H3, H4) |
| `namespace_pod_container:…` | CPU, memoria, cada cuánto paró su límite a cada contenedor ([ADR 0003](../docs/adr/0003-metric-throttled-periods.md)) y cuánto esperó por una CPU (H1, H3) |
| `namespace_deployment_pod:time_to_ready:seconds` | Segundos hasta que un pod nuevo está listo ([ADR 0002](../docs/adr/0002-metric-time-to-ready.md)) (H4a) |
| `kyverno:pod_admission…`, `istiod:sidecar_injection…` | Lo que tarda la admisión de un pod nuevo ([ADR 0022](../docs/adr/0022-the-time-of-the-admission.md)) (H4b) |
| `namespace_service:outlier_ejections_…` | Réplicas que sacó el circuit breaker ([ADR 0004](../docs/adr/0004-metric-circuit-breaker-ejections.md)) (H4c) |
| `node_direction:cilium_drops…` | Paquetes que tiró una NetworkPolicy (H2) |

## Mirarlo

```sh
kubectl port-forward -n monitoring svc/kube-prometheus-stack-grafana 3000:80
```

En <http://localhost:3000>, sin contraseña y solo para mirar: un panel se cambia en git.

- **Recovery (MTTR), la recuperación:** lo que cuesta un pod-kill, para Kubernetes y para el usuario.
- **Witness user, el testigo:** lo que vio el testigo, y si k6 envió toda su carga.
- **Scenario, el escenario:** los servicios y los contenedores de un escenario, o de varios para compararlos.
- **Isolation (E3), el aislamiento:** el vecino ruidoso y el intruso.

Si algo sale vacío, pregúntale a Prometheus a quién no puede leer: puerto 9090 de `svc/kube-prometheus-stack-prometheus`, página `/targets`.

## Sacar los resultados

Prometheus lo pierde todo con su pod. La campaña saca sola cada ejecución, con [`export.py`](export.py).
