# Una aplicación para cada herramienta

*[English](README.md)*

Cada archivo dice de dónde viene una herramienta, su versión y su namespace. Sus ajustes están en [`values/`](../../../values/README.es.md). La oleada es el orden: lo que está en la oleada 1 espera a que la 0 esté lista.

| Archivo | Qué es |
|---|---|
| [`istio-base.yaml`](istio-base.yaml) | Los tipos de objeto de Istio. Oleada 0 |
| [`gateway-api.yaml`](gateway-api.yaml) | Los tipos de Gateway API, que usa la entrada pública. Oleada 0 |
| [`kube-prometheus-stack.yaml`](kube-prometheus-stack.yaml) | Prometheus y Grafana. Oleada 0 |
| [`chaos-mesh.yaml`](chaos-mesh.yaml) | Chaos Mesh, que provoca los fallos. Oleada 0 |
| [`k6.yaml`](k6.yaml) | El namespace y los scripts de la carga ([`k6/`](../../../k6/README.es.md)). Oleada 0 |
| [`metrics-server.yaml`](metrics-server.yaml) | Cuánta CPU usa cada pod, para el autoescalador. Solo en kind: AKS trae el suyo. Oleada 0 |
| [`istiod.yaml`](istiod.yaml) | istiod, que añade el proxy a cada pod nuevo. Oleada 1 |
| [`istio-cni.yaml`](istio-cni.yaml) | El agente de Istio en cada nodo, que manda el tráfico de cada pod a su proxy. Oleada 1 |
| [`kyverno.yaml`](kyverno.yaml) | Kyverno, que comprueba cada pod nuevo de B y D. Oleada 1 |
| [`cert-manager.yaml`](cert-manager.yaml) | cert-manager, que consigue el certificado de la entrada pública. Oleada 1 |
| [`observability.yaml`](observability.yaml) | Nuestras reglas y paneles ([`observability/`](../../../observability/README.es.md)). Oleada 1 |
| [`kyverno-policies.yaml`](kyverno-policies.yaml) | Nuestras políticas de Kyverno ([`kustomize/policies/`](../../../kustomize/policies/README.es.md)). Oleada 2 |
