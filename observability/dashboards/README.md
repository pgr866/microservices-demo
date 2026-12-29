# The dashboards of Grafana

*[Español](README.es.md)*

Four pages of charts, as code: in Grafana they can only be looked at, and are changed here. How to open them: [`observability/`](../README.md#look).

| File | What it is |
|---|---|
| [`mttr.json`](mttr.json) | **Recovery (MTTR):** the two recovery times after a pod-kill (H4) |
| [`witness.json`](witness.json) | **Witness user:** what the witness saw, and whether k6 sent all its load |
| [`scenario.json`](scenario.json) | **Scenario:** the services, the containers and the circuit breaker of one scenario or of several |
| [`isolation.json`](isolation.json) | **Isolation (E3):** the noisy neighbor (H3) and the intruder (H2) |
