# Los paneles de Grafana

*[English](README.md)*

Cuatro páginas de gráficas, como código: en Grafana solo se pueden mirar, y se cambian aquí. Cómo abrirlas: [`observability/`](../README.es.md#mirarlo).

| Archivo | Qué es |
|---|---|
| [`mttr.json`](mttr.json) | **Recovery (MTTR), la recuperación:** los dos tiempos de recuperación después de un pod-kill (H4) |
| [`witness.json`](witness.json) | **Witness user, el testigo:** lo que vio el testigo, y si k6 envió toda su carga |
| [`scenario.json`](scenario.json) | **Scenario, el escenario:** los servicios, los contenedores y el circuit breaker de un escenario o de varios |
| [`isolation.json`](isolation.json) | **Isolation (E3), el aislamiento:** el vecino ruidoso (H3) y el intruso (H2) |
