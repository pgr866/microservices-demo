# An application for each tool

*[Español](README.es.md)*

Each file says where a tool comes from, its version and its namespace. Its settings are in [`values/`](../../../values/README.md). The wave is the order: what is in wave 1 waits until wave 0 is ready.

| File | What it is |
|---|---|
| [`istio-base.yaml`](istio-base.yaml) | The kinds of object of Istio. Wave 0 |
| [`gateway-api.yaml`](gateway-api.yaml) | The kinds of Gateway API, which the public entrance uses. Wave 0 |
| [`kube-prometheus-stack.yaml`](kube-prometheus-stack.yaml) | Prometheus and Grafana. Wave 0 |
| [`chaos-mesh.yaml`](chaos-mesh.yaml) | Chaos Mesh, which provokes the faults. Wave 0 |
| [`k6.yaml`](k6.yaml) | The namespace and the scripts of the load ([`k6/`](../../../k6/README.md)). Wave 0 |
| [`metrics-server.yaml`](metrics-server.yaml) | How much CPU each pod uses, for the autoscaler. Only in kind: AKS brings its own. Wave 0 |
| [`istiod.yaml`](istiod.yaml) | istiod, which adds the proxy to each new pod. Wave 1 |
| [`istio-cni.yaml`](istio-cni.yaml) | The agent of Istio in each node, which sends the traffic of each pod to its proxy. Wave 1 |
| [`kyverno.yaml`](kyverno.yaml) | Kyverno, which checks each new pod of B and D. Wave 1 |
| [`cert-manager.yaml`](cert-manager.yaml) | cert-manager, which gets the certificate of the public entrance. Wave 1 |
| [`observability.yaml`](observability.yaml) | Our rules and dashboards ([`observability/`](../../../observability/README.md)). Wave 1 |
| [`kyverno-policies.yaml`](kyverno-policies.yaml) | Our policies of Kyverno ([`kustomize/policies/`](../../../kustomize/policies/README.md)). Wave 2 |
