# Observability: Prometheus and Grafana

*[Español](README.es.md)*

How the experiment is measured. **No service of the shop measures anything: tools measure it all from outside,** the same in the 4 scenarios. Prometheus reads those numbers every 15 s, the rules of this folder turn them into the ones that each hypothesis needs, Grafana draws them, and a script takes them out to CSV before the cluster is destroyed.

| File | What it is |
|---|---|
| [`monitors.yaml`](monitors.yaml) | Who else Prometheus reads, besides what its chart already does |
| [`rules.yaml`](rules.yaml) | The queries of the experiment |
| [`dashboards/`](dashboards) | The four dashboards of Grafana |
| [`export.py`](export.py) | The results, to CSV |
| [`kustomization.yaml`](kustomization.yaml) | Joins the first three. Argo CD applies it |

Prometheus and Grafana come from a Helm chart with everything, `kube-prometheus-stack`, with the settings of [`values/prometheus-values.yaml`](../values/prometheus-values.yaml).

## How it works

- **Prometheus:** a database that collects and keeps measurements as **time series**. It asks for them itself every 15 s (*scrape*), from each tool that publishes them.
- **Series:** a number over time with its labels (for example, the 503 errors of `frontend` in B). Each combination is a series, and takes memory.
- **Counter:** requests since it started; it only goes up. Its **rate** is how much it went up per second in the last minute.
- **Histogram:** how many requests took less than 25 ms, than 50… From there comes the **p95:** the time under which 95 % of the pages fall.
- ***Recording rule*:** a formula with a name that Prometheus works out every 15 s and keeps. That way the dashboards and the CSV read the result already worked out, instead of each having its own copy of the formula.
- **ServiceMonitor and PodMonitor:** objects that tell Prometheus which pods to collect measurements from and on which port.
- ***Remote write*:** the other way round, the program sends its numbers. k6 uses it, because its pod is deleted at the end and the last of them would be lost.
- **Grafana:** draws what it reads from Prometheus. It keeps nothing.

## Who gives each number

| Who | What | For |
|---|---|---|
| **cAdvisor,** inside the kubelet of each node | The CPU and the memory of each container, how much its limit holds it back and how long it waits for a CPU | H1, H3 |
| **kube-state-metrics** | When each pod was created and when it was ready | H4a |
| **The Istio proxy** of each pod | Calls between services, failures, latency, and the replicas that the circuit breaker took out | H4c |
| **Kyverno and istiod** | How long they take with each new pod | H4b |
| **Cilium** | The packets that a NetworkPolicy dropped: who stopped the intruder | H2 |
| **k6** | What the user saw: how long each page takes and whether it fails | H1, H3, H4 |

### The queries

| Rules | What they give |
|---|---|
| `namespace_service:istio_requests…`, `…istio_request_duration…` | Calls, failures and latency of each service |
| `namespace_role:k6_…` | Pace, failures and latency of the load and of the witness, and what k6 had to send and didn't |
| `namespace_pod_container:…` | CPU, memory, throttling and the wait for the CPU of each container |
| `namespace_deployment_pod:time_to_ready:seconds` | Seconds until a new pod is ready |
| `kyverno:pod_admission…`, `istiod:sidecar_injection…` | What the admission of a new pod takes |
| `namespace_service:outlier_ejections_…` | Replicas that the circuit breaker took out |
| `node_direction:cilium_drops…` | Packets that a NetworkPolicy dropped |

**Three metrics are our own.** They aren't new data, but calculations over those above:

- **Time until the new pod is ready** = when it was ready − when it was created ([ADR 0002](../docs/adr/0002-metric-time-to-ready.md)).
- **How much the CPU limit holds back** = periods of 100 ms throttled / total periods of the last minute ([ADR 0003](../docs/adr/0003-metric-throttled-periods.md)).
- **Replicas ejected by the circuit breaker** = the maximum of what the proxies that call the service say. Each one has its own circuit breaker: if two eject the same replica, the maximum is 1 ([ADR 0004](../docs/adr/0004-metric-circuit-breaker-ejections.md)).

## Look at it

The two pages are opened with `kubectl port-forward`, which only someone who already has access to the cluster can use. That is why they ask for no password. Each command keeps its terminal busy; Ctrl+C closes it.

To have something to look at, a scenario with a load (~9 min, with a pod-kill after 5):

```sh
python3 argocd/scenario.py up boutique-d
FAULT=chaos/e2-pod-kill.yaml k6/run.sh boutique-d d-1
```

### Grafana

```sh
kubectl port-forward -n monitoring svc/kube-prometheus-stack-grafana 3000:80
```

At <http://localhost:3000/dashboards>. Top left, *Scenario* chooses the scenario, or several to compare them; top right, the time shown (in UTC: one hour behind Spain in winter). The *i* of each panel says what it shows.

| Dashboard | What for | Where to look |
|---|---|---|
| [Recovery (MTTR)](http://localhost:3000/d/boutique-mttr) | A pod-kill | *Seconds from creation to ready*: how long the new pod took. *Failed page loads of the witness*: what the user noticed |
| [Witness user](http://localhost:3000/d/boutique-witness) | What the witness saw | *Page loads per second* is around 10; if it drops, something fails it. *Iterations that k6 dropped* has to be 0 |
| [Scenario](http://localhost:3000/d/boutique-scenario) | The services and the containers | *Share of failed calls*: which service fails. *Periods throttled by the CPU limit*: whom its limit holds back. *Replicas ejected by the circuit breaker* |
| [Isolation (E3)](http://localhost:3000/d/boutique-isolation) | The noisy neighbor and the intruder | *The apps, waiting for CPU*: who suffers the neighbor. *Packets dropped by a NetworkPolicy*: the signature of the «no» to the intruder |

**It is read-only.** The dashboards are JSON files in git: Kustomize keeps them in a ConfigMap, Grafana mounts it and reads it every 30 s. A dashboard is changed in git, and appears without restarting anything.

### Prometheus

```sh
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090:9090
```

- **<http://localhost:9090/query>:** a query, and *Execute*. *Table* gives the value of now, and *Graph*, how it evolves.
- **<http://localhost:9090/targets>:** whom it reads, and whether it can. **It is the first thing to look at if something comes out empty:** everything has to be `UP`.
- **<http://localhost:9090/rules>:** the queries of the experiment, and whether any fails.

To try:

```promql
namespace_role:k6_request_duration_milliseconds:p95_rate1m
topk(3, namespace_pod_container:cpu_throttled_periods:ratio_rate1m{namespace="boutique-d"})
namespace_deployment_pod:time_to_ready:seconds{deployment="productcatalogservice"}
namespace_service:outlier_ejections_active:max{service="productcatalogservice"}
prometheus_tsdb_head_series
```

In order: the p95 of the load and of the witness; the three containers that their limit holds back the most; how long each pod of the catalog took to be ready; how many of its replicas are ejected; and how many series Prometheus keeps (~2,500 with one scenario).

## Decisions

- **Only what something reads is kept.** Each source has its list of metrics: from ~23,200 series to ~2,500. Without that, Prometheus ran out of memory, because the campaign deploys a scenario in each run and the series of a deleted pod stay for 2-3 h. **A new query needs its metric in that list,** or it comes out empty, without any error (fault 33).
- **Read every 15 s, rates over 1 min.** It is enough: a counter loses nothing between readings, and the recovery times come from timestamps.
- **Temporary disk** (7 days or 2 GB). It is deleted with the pod, so the campaign takes each run out to CSV at the end, with [`export.py`](export.py).
- **`allow-prometheus`, in B and D.** The total block of the network also stopped Prometheus. A NetworkPolicy opens to it only the metrics port of the proxies.
- **H4b doesn't come from the API server:** in AKS they are two copies, and Prometheus would mix their counters (fault 59). That is why Kyverno and istiod measure it ([ADR 0022](../docs/adr/0022-the-time-of-the-admission.md)).
- **Without what isn't used:** neither the ~30 dashboards of the chart (they would come out empty), nor alerts, nor plugins.

## Traps of the queries

- **Empty isn't zero.** A query without data gives no error, so it doesn't tell «nothing happened» from «it isn't measured». That is why the rules give 0 if nothing happened.
- **`rate()` doesn't see the errors of a short fault.** It compares each reading with the one before, and the count of 503 errors begins to exist with the first one: it has none before. That is why what there is now minus what there was 1 min ago is taken, and 0 if it didn't exist then (fault 34).
- **First the rate of each replica, then the sum.** Two replicas with 5,000 calls each add up to 10,000; if one dies, the sum drops to 5,000, `rate()` thinks that the count has gone back to 0 and takes those 5,000 as new calls.
- **The latest hasn't arrived yet.** The kubelet delivers up to 23 s late and k6 sends every 5 s, so their rules look 30 and 15 s back.
- **The p95 of Istio is approximate,** because it comes from the thresholds of its histogram. The exact one is that of k6.

Where each query comes from, and how it was tested, in the [note](../docs/notes/observability.md).
