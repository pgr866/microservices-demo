# What changes in AKS

*[Español](README.es.md)*

They are added to those of [`values/`](../README.md), and win over them.

| File | What it is |
|---|---|
| [`kyverno-values.yaml`](kyverno-values.yaml) | Three copies of Kyverno: if none answers, no pod gets into B or D |
| [`prometheus-values.yaml`](prometheus-values.yaml) | More memory for Prometheus: a session of the campaign lasts up to 10 h |
