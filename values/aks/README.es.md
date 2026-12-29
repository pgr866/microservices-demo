# Lo que cambia en AKS

*[English](README.md)*

Se suman a los de [`values/`](../README.es.md), y mandan sobre ellos.

| Archivo | Qué es |
|---|---|
| [`kyverno-values.yaml`](kyverno-values.yaml) | Tres copias de Kyverno: si no contesta ninguna, no entra ningún pod en B ni en D |
| [`prometheus-values.yaml`](prometheus-values.yaml) | Más memoria para Prometheus: una sesión de la campaña dura hasta 10 h |
