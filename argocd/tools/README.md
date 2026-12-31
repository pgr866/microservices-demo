# The tools

*[Español](README.es.md)*

An application of Argo CD for each tool: where it comes from, its version and its namespace. Its settings are in [`values/`](../../values/README.md). They are always installed, and follow `main` by themselves.

**The wave is the order:** what is in wave 1 waits until wave 0 is ready. First the kinds of object of Istio, then istiod and Kyverno, and last the policies of Kyverno. The scenarios don't go in waves: `scenario.py` waits until the tools are ready.

| File | Wave | What it installs |
|---|---|---|
| [`templates/istio-base.yaml`](templates/istio-base.yaml) | 0 | The kinds of object of Istio |
| [`templates/gateway-api.yaml`](templates/gateway-api.yaml) | 0 | The kinds of Gateway API, which the public entrance uses |
| [`templates/kube-prometheus-stack.yaml`](templates/kube-prometheus-stack.yaml) | 0 | Prometheus and Grafana |
| [`templates/chaos-mesh.yaml`](templates/chaos-mesh.yaml) | 0 | Chaos Mesh, which provokes the faults |
| [`templates/k6.yaml`](templates/k6.yaml) | 0 | The namespace and the scripts of the load ([`k6/`](../../k6/README.md)) |
| [`templates/metrics-server.yaml`](templates/metrics-server.yaml) | 0 | How much CPU each pod uses, for the autoscaler. Only in kind: AKS brings its own |
| [`templates/istiod.yaml`](templates/istiod.yaml) | 1 | istiod, which adds the proxy to each new pod |
| [`templates/istio-cni.yaml`](templates/istio-cni.yaml) | 1 | The agent of Istio on each node, which sends the traffic of each pod to its proxy |
| [`templates/kyverno.yaml`](templates/kyverno.yaml) | 1 | Kyverno, which checks each new pod of B and D |
| [`templates/cert-manager.yaml`](templates/cert-manager.yaml) | 1 | cert-manager, which gets the certificate of the public entrance |
| [`templates/observability.yaml`](templates/observability.yaml) | 1 | Our rules and dashboards ([`observability/`](../../observability/README.md)) |
| [`templates/kyverno-policies.yaml`](templates/kyverno-policies.yaml) | 2 | Our policies of Kyverno ([`kustomize/policies/`](../../kustomize/policies/README.md)) |

It is a Helm chart only to say in one place, [`../tools.yaml`](../tools.yaml), which revision they read and whether it is AKS. [`values.yaml`](values.yaml) has both, to render it by hand:

```sh
helm template argocd/tools                  # what Argo CD would get in kind
helm template argocd/tools --set aks=true   # and in AKS
```

A single one, in the cluster, and the reason if something of it fails:

```sh
kubectl get application istiod -n argocd
kubectl describe application istiod -n argocd     # in Status, Conditions and Operation State
```

**A new version** is changed in its file here and arrives when it is merged into `main`. If it brings an image that runs in B and D, the image goes first, in [`ci/mirrors.txt`](../../ci/README.md#the-images).
