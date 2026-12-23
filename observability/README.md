# Observability

How the experiment is measured. Prometheus reads a few numbers every 15 s, the rules of this folder turn them into the ones that each hypothesis needs, Grafana draws them, and a script takes them out to CSV before the cluster is destroyed. No service has a line of code for it, so it is the same in the four scenarios. Prometheus and Grafana come from a chart ([`values/prometheus-values.yaml`](../values/prometheus-values.yaml)); why it is like this, in the [note](../docs/notas/observability.md).

| File | What it is |
|---|---|
| [`monitors.yaml`](monitors.yaml) | Who else Prometheus reads, besides what the chart does |
| [`rules.yaml`](rules.yaml) | The queries of the experiment |
| [`dashboards/`](dashboards) | The four dashboards of Grafana |
| [`export.py`](export.py) | The results, to CSV |
| [`kustomization.yaml`](kustomization.yaml) | Joins the first three. Argo CD applies it |

## Who gives each number

| Who | What |
|---|---|
| The kubelet of each node | CPU and memory of each container |
| kube-state-metrics | When each pod was created and when it was ready |
| The Istio proxy of each pod | Calls, failures, latency, and the replicas that the circuit breaker took out |
| Kyverno and istiod | How long they take with each new pod |
| Cilium | The packets that a NetworkPolicy dropped |
| k6 | What the user saw. It isn't read: it sends its numbers |

Only the metrics that something reads are kept, by a list for each source. **A new query needs its metric in that list,** or it comes back empty, without an error.

## The queries

| Rules | For |
|---|---|
| `namespace_service:istio_requests…`, `…istio_request_duration…` | Calls, failures and latency of each service (H1, H4) |
| `namespace_role:k6_…` | Pace, failures and latency of the load and of the witness; what k6 had to send and didn't (H1, H3, H4) |
| `namespace_pod_container:…` | CPU, memory, how often its limit stopped each container ([ADR 0003](../docs/adr/0003-metric-throttled-periods.md)) and how long it waited for a CPU (H1, H3) |
| `namespace_deployment_pod:time_to_ready:seconds` | Seconds until a new pod is ready ([ADR 0002](../docs/adr/0002-metric-time-to-ready.md)) (H4a) |
| `kyverno:pod_admission…`, `istiod:sidecar_injection…` | What the admission of a new pod takes ([ADR 0022](../docs/adr/0022-the-time-of-the-admission.md)) (H4b) |
| `namespace_service:outlier_ejections_…` | Replicas that the circuit breaker took out ([ADR 0004](../docs/adr/0004-metric-circuit-breaker-ejections.md)) (H4c) |
| `node_direction:cilium_drops…` | Packets that a NetworkPolicy dropped (H2) |

## Look

```sh
kubectl port-forward -n monitoring svc/kube-prometheus-stack-grafana 3000:80
```

In <http://localhost:3000>, without a password and only to look: a dashboard is changed in git.

- **Recovery (MTTR):** what a pod-kill costs, for Kubernetes and for the user.
- **Witness user:** what the witness saw, and whether k6 sent all its load.
- **Scenario:** the services and containers of one scenario, or of several to compare.
- **Isolation (E3):** the noisy neighbor and the intruder.

If something comes out empty, ask Prometheus whom it can't read: port 9090 of `svc/kube-prometheus-stack-prometheus`, page `/targets`.

## Take the results out

Prometheus loses everything with its pod. The campaign takes out each run by itself; by hand:

```sh
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090 &
python3 observability/export.py --since 2h --out results/<session>
```
