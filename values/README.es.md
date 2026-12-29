# Los ajustes de las herramientas

*[English](README.md)*

Cómo se instala cada herramienta, igual en kind y en AKS: una herramienta viene de un chart de sus autores, y aquí está solo lo que le cambiamos. Qué versión, en [`argocd/tools/`](../argocd/tools/templates).

| Archivo | Qué es |
|---|---|
| [`argocd-values.yaml`](argocd-values.yaml) | Argo CD: su página web es solo para mirar, y nunca toca los fallos |
| [`istiod-values.yaml`](istiod-values.yaml) | Istio: sin reintentos, 1 s para abrir una conexión, y la imagen y los recursos del proxy |
| [`istio-cni-values.yaml`](istio-cni-values.yaml) | El agente de Istio en cada nodo: cuánto reserva |
| [`kyverno-values.yaml`](kyverno-values.yaml) | Kyverno: solo para B y D |
| [`chaos-mesh-values.yaml`](chaos-mesh-values.yaml) | Chaos Mesh: solo en los escenarios que se lo permiten |
| [`prometheus-values.yaml`](prometheus-values.yaml) | Prometheus y Grafana: solo las métricas que algo lee |
| [`cert-manager-values.yaml`](cert-manager-values.yaml) | cert-manager: el certificado de la entrada pública |
| [`aks/`](aks) | Lo que cambia en AKS, por encima del mismo archivo de aquí: tres copias de Kyverno, y más memoria para Prometheus |
| [`kind/`](kind) | Lo que solo tiene kind, porque AKS trae lo suyo: Cilium, la red, y metrics-server |
