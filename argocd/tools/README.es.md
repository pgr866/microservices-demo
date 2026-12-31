# Las herramientas

*[English](README.md)*

Una aplicación de Argo CD para cada herramienta: de dónde viene, su versión y su namespace. Sus ajustes están en [`values/`](../../values/README.es.md). Están siempre instaladas, y siguen a `main` solas.

**La oleada es el orden:** lo que está en la oleada 1 espera a que la 0 esté lista. Primero los tipos de objeto de Istio, luego istiod y Kyverno, y al final las políticas de Kyverno. Los escenarios no van en oleadas: `scenario.py` espera a que las herramientas estén listas.

| Archivo | Oleada | Qué instala |
|---|---|---|
| [`templates/istio-base.yaml`](templates/istio-base.yaml) | 0 | Los tipos de objeto de Istio |
| [`templates/gateway-api.yaml`](templates/gateway-api.yaml) | 0 | Los tipos de Gateway API, que usa la entrada pública |
| [`templates/kube-prometheus-stack.yaml`](templates/kube-prometheus-stack.yaml) | 0 | Prometheus y Grafana |
| [`templates/chaos-mesh.yaml`](templates/chaos-mesh.yaml) | 0 | Chaos Mesh, que provoca los fallos |
| [`templates/k6.yaml`](templates/k6.yaml) | 0 | El namespace y los scripts de la carga ([`k6/`](../../k6/README.es.md)) |
| [`templates/metrics-server.yaml`](templates/metrics-server.yaml) | 0 | Cuánta CPU usa cada pod, para el autoescalador. Solo en kind: AKS trae el suyo |
| [`templates/istiod.yaml`](templates/istiod.yaml) | 1 | istiod, que añade el proxy a cada pod nuevo |
| [`templates/istio-cni.yaml`](templates/istio-cni.yaml) | 1 | El agente de Istio en cada nodo, que manda el tráfico de cada pod a su proxy |
| [`templates/kyverno.yaml`](templates/kyverno.yaml) | 1 | Kyverno, que comprueba cada pod nuevo de B y D |
| [`templates/cert-manager.yaml`](templates/cert-manager.yaml) | 1 | cert-manager, que consigue el certificado de la entrada pública |
| [`templates/observability.yaml`](templates/observability.yaml) | 1 | Nuestras reglas y paneles ([`observability/`](../../observability/README.es.md)) |
| [`templates/kyverno-policies.yaml`](templates/kyverno-policies.yaml) | 2 | Nuestras políticas de Kyverno ([`kustomize/policies/`](../../kustomize/policies/README.es.md)) |

Es un chart de Helm solo para decir en un único sitio, [`../tools.yaml`](../tools.yaml), qué revisión leen y si es AKS. [`values.yaml`](values.yaml) tiene las dos cosas para generarlo a mano:

```sh
helm template argocd/tools                  # lo que recibiría Argo CD en kind
helm template argocd/tools --set aks=true   # y en AKS
```

Una sola, en el clúster, y si algo le falla, el motivo:

```sh
kubectl get application istiod -n argocd
kubectl describe application istiod -n argocd     # en Status, Conditions y Operation State
```

**Una versión nueva** se cambia en su fichero de aquí y llega al fusionarla en `main`. Si trae una imagen que corre en B y D, antes va la imagen, en [`ci/mirrors.txt`](../../ci/README.es.md#las-imágenes).
