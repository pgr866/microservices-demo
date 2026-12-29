# The settings of the tools

*[Español](README.es.md)*

How each tool is installed, in kind and in AKS alike: a tool comes from a chart of its authors, and here is only what we change in it. Which version, in [`argocd/tools/`](../argocd/tools/templates).

| File | What it is |
|---|---|
| [`argocd-values.yaml`](argocd-values.yaml) | Argo CD: its web page is only to look, and it never touches the faults |
| [`istiod-values.yaml`](istiod-values.yaml) | Istio: no retries, 1 s to open a connection, and the image and the resources of the proxy |
| [`istio-cni-values.yaml`](istio-cni-values.yaml) | The agent of Istio in each node: how much it reserves |
| [`kyverno-values.yaml`](kyverno-values.yaml) | Kyverno: only for B and D |
| [`chaos-mesh-values.yaml`](chaos-mesh-values.yaml) | Chaos Mesh: only in the scenarios that let it |
| [`prometheus-values.yaml`](prometheus-values.yaml) | Prometheus and Grafana: only the metrics that something reads |
| [`cert-manager-values.yaml`](cert-manager-values.yaml) | cert-manager: the certificate of the public entrance |
| [`aks/`](aks) | What changes in AKS, over the same file of here: three copies of Kyverno, and more memory for Prometheus |
| [`kind/`](kind) | What only kind has, because AKS brings its own: Cilium, the network, and metrics-server |
