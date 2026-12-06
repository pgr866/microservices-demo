# Observability

What the experiment measures, and how it gets it out of the cluster before it is destroyed (Task 14): Prometheus and Grafana from [kube-prometheus-stack](https://github.com/prometheus-community/helm-charts/tree/main/charts/kube-prometheus-stack), installed with the values of [`kind/prometheus-values.yaml`](../kind/prometheus-values.yaml), and this directory on top of it. Nothing is instrumented in the code of the services: every metric comes from Kubernetes, the agent of Cilium, the Istio proxies or k6 ([`k6/`](../k6/README.md)), the same in the four scenarios. The model, the measurements and what they mean are in the [note](../docs/notas/observability.md); the install, in [`kind/README.md`](../kind/README.md#prometheus-and-grafana).

| File | What it holds |
|---|---|
| [`monitors.yaml`](monitors.yaml) | What Prometheus reads beyond the defaults of the chart: the agent of Cilium, istiod, the proxy of every pod of the mesh, and Kyverno |
| [`rules.yaml`](rules.yaml) | The queries of each hypothesis, as recording rules; the three custom metrics among them |
| [`dashboards/`](dashboards) | The dashboards of Grafana, as JSON: recovery (MTTR), the user who watches, one per scenario, and the isolation (E3) |
| [`export.py`](export.py) | Exports every recording rule over a time range to CSV, before the cluster is destroyed |
| [`kustomization.yaml`](kustomization.yaml) | All of it, in the namespace `monitoring`, with the dashboards in one ConfigMap |

Argo CD applies it, after the chart, which brings the CRDs of the monitors and rules ([`argocd/README.md`](../argocd/README.md#at-rest)): a change here goes in git, and one made by hand is put back within seconds. In a cluster without it, or to try one with `tools` pointed at a branch:

```sh
kubectl apply -k observability
kubectl delete -k observability
```

## Where each metric comes from

| What | Source | Scraped from |
|---|---|---|
| CPU, memory and throttling of each container, and how long it waited for a CPU | cAdvisor, in the kubelet of each node | The chart (`/metrics/cadvisor`) |
| State of each pod, when it was created and when it became ready | kube-state-metrics, from the API | The chart |
| Time to create a pod, and each step of its admission | The API server | The chart, trimmed to those series |
| Packets dropped by a NetworkPolicy, per node | The agent of Cilium, port 9962 ([`kind/cilium-values.yaml`](../kind/cilium-values.yaml)) | `cilium-agent` |
| Requests, failures and latency of each call; ejections of the circuit breaker | The Istio proxy of each pod, port 15090 | `istio-proxies` |
| Config pushed to the proxies, sidecars injected | istiod, port 15014 | `istiod` |
| Decisions of Kyverno per namespace | Kyverno's admission controller, port 8000 | `kyverno` |
| CPU, memory and CPU pressure of each node | node-exporter (in kind, the whole host, once per node) | The chart |
| What k6 measured: requests, failures and latency of the load and of the witness, iterations started and dropped | k6, which pushes them every 5 s (remote write, [`k6/job.yaml`](../k6/job.yaml)); the latency as a native histogram | Not scraped: Prometheus receives them (`enableRemoteWriteReceiver`) |

Of each source, only the series that something reads are kept, by a list: in [`monitors.yaml`](monitors.yaml) for Cilium and the proxies, and in [`kind/prometheus-values.yaml`](../kind/prometheus-values.yaml) for the rest. A new query needs its metric there, or it comes back empty, with no error. What isn't kept is still where it comes from, to ask it directly: the probes in the kubelet, the other counters of each proxy ([`kind/README.md`](../kind/README.md)).

In B and D, the NetworkPolicies let Prometheus into each pod on 15090 only (`allow-prometheus` in [`netpol-shop.yaml`](../kustomize/components/security/netpol-shop.yaml)); the watch, load and e2e pods bring the same rule in their own policy, and so does the namespace `k6` ([`k6/netpol.yaml`](../k6/netpol.yaml)), which also lets k6 out to Prometheus on 9090, to push its metrics.

## The queries

Every query of the experiment is a recording rule in [`rules.yaml`](rules.yaml), evaluated every 15 s, with the label `namespace` for the scenario: the dashboards and the export read the same series, and a query is written once. The three custom metrics have an ADR each.

| Rule | What it measures | Hypothesis |
|---|---|---|
| `namespace_service:istio_requests:rate1m` | Calls per second to each service | H1 |
| `namespace_service:istio_requests_failed:increase1m`, `…:ratio_increase1m` | Failed calls of the last minute, and their share | H4 |
| `namespace_service:istio_request_duration_milliseconds:p95_rate1m`, `…:p50_rate1m` | Slowest calls (p95) and median, from the proxy's buckets | H1 |
| `namespace:witness_requests:rate1m`, `…_failed:increase1m`, `…_duration_milliseconds:p95_rate1m` | The user who watches ([`k6/witness.js`](../k6/witness.js)), as its own Istio proxy saw it: pace, failures and slowest pages | H4 |
| `namespace_role:k6_requests:rate1m`, `…_failed:increase1m`, `…_duration_milliseconds:p95_rate1m`, `…:p50_rate1m` | What k6 measured, per scenario, run and role (load, witness, calibration): pace, failures and latency, from its native histogram | H1, H3, H4 |
| `namespace_role:k6_iterations:rate1m`, `namespace_role:k6_dropped_iterations:increase1m`, `namespace_role:k6_journeys_failed:increase1m` | The iterations k6 started and dropped (whether it sent the rate asked), and the purchases of the witness that failed | Validity of a run, H4 |
| `namespace_pod_container:cpu_usage_seconds:rate1m`, `…:memory_working_set_bytes` | CPU and memory of each container | H1, H3 |
| `namespace_pod_container:cpu_throttled_periods:ratio_rate1m` | Share of periods throttled by the CPU limit ([ADR 0003](../docs/adr/0003-metric-throttled-periods.md)) | H1, H3 |
| `namespace_pod_container:cpu_waiting_seconds:rate1m` | Share of the time in which the container had something to run and no CPU for it, because others had them or its limit stopped it | H3, validity of a run |
| `namespace_deployment_pod:time_to_ready:seconds` | Seconds from a pod's creation to ready ([ADR 0002](../docs/adr/0002-metric-time-to-ready.md)) | H4a, H4b |
| `kyverno:pod_admission_duration_seconds:mean_rate1m`, `istiod:sidecar_injection_duration_seconds:mean_rate1m` | Time that Kyverno took with each new pod (B and D, two questions for each: the three policies and the signature of its images; it isn't asked in A and C), divided by the pods that istiod admitted, and istiod to add its proxy (the four alike): the admission of H4b, the same in kind and AKS ([ADR 0022](../docs/adr/0022-the-time-of-the-admission.md), [0025](../docs/adr/0025-the-scenarios-run-the-images-of-the-registry.md)) | H4b |
| `apiserver:pod_create_duration_seconds:mean_rate1m`, `name:apiserver_admission_webhook_duration_seconds:mean_rate1m` | Time to create a pod in the API server, what it does inside included, and per webhook. Only where the API server is one: empty where the one that answers changes, as in AKS | H4b, in kind |
| `namespace_service:outlier_ejections_active:max`, `…_enforced:increase1m` | Replicas ejected by the circuit breaker ([ADR 0004](../docs/adr/0004-metric-circuit-breaker-ejections.md)). The proxies only have the counter of a service with a circuit breaker: the rules give 0 to the rest of those that are called | H4c |
| `node_direction:cilium_drops_policy_denied:increase1m` | Packets dropped by a NetworkPolicy, per node | H2 |

What makes a query lie without an error, and how these avoid it (faults 33 and 34 of the [fault catalog](../docs/fault-catalog.md)):

- **A metric that never arrives** gives an empty result, not an error: a target Prometheus can't reach, a monitor that matches no pod, a name misspelled, a metric that isn't in the list of those kept. Check that each source has its targets up (below), and that the export lists no query with 0 series where the scenario had some. The CI sees part of it, without a cluster: that every metric of a rule or a panel is on the list of its source, and that every rule that a panel or a script names exists ([`ci/`](../ci/README.md)).
- **A window shorter than two scrapes** is empty: every rate here uses 1 min, four scrapes.
- **A series born during a failure** carries every failure in its first sample, and `rate()` or `increase()` only see what it grows afterwards: the failures and the drops are counted as the value now minus the value a minute ago, a missing series counting as 0.
- **A source that sends late** is missing its last seconds when a rule looks at this very moment: the rules of k6 are evaluated 15 s in the past (`query_offset`) and those of the containers (CPU, throttling, waiting and memory) 30 s, and their curves end that much later than the others.
- **A container without a limit** has no throttling series: the rule gives it 0, so that A and C don't drop out of a comparison.
- **A percentile or a ratio over several scenarios** blends them: every rule keeps `namespace`, and sums the buckets per scenario and service before the quantile.
- **A percentile that k6 computed itself** can't be added or averaged: one per answer code, each over the whole run (fault 37). k6 sends a native histogram instead, and the rules compute the percentile from its buckets; the exact numbers of a run are in its summary ([`k6/collect.py`](../k6/collect.py)).

## Check the targets

```sh
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090 &
curl -s localhost:9090/api/v1/targets | python3 -c 'import json,sys,collections; c=collections.Counter((t["scrapePool"], t["health"]) for t in json.load(sys.stdin)["data"]["activeTargets"]); [print(*k, n) for k, n in sorted(c.items())]'
```

`up` is 1 for each target read in its last scrape and 0 for one that failed, with the error in the targets page (`http://localhost:9090/targets`): `context deadline exceeded` is a NetworkPolicy that drops the scrape. A target that doesn't exist, a pod a DaemonSet never got to (fault 32), has no `up` at all.

## Dashboards

Grafana mounts the ConfigMap `boutique-dashboards` that Kustomize generates from [`dashboards/`](dashboards) and reads the files again every 30 s. They are read-only in the browser: a change goes in the JSON, in git.

```sh
kubectl port-forward -n monitoring svc/kube-prometheus-stack-grafana 3000:80 &   # http://localhost:3000, as a viewer with no password
```

- **Recovery (MTTR):** the seconds until each new pod is ready, the ready replicas of each Deployment, the failures of the user who watches and of each service, and the time to admit a pod: from Kyverno and istiod, and from the API server where it is one.
- **Witness user:** the pace, failures and slowest pages of the witness of k6, as k6 measured them and as its own proxy saw them; and whether the load generator sent what it was asked (iterations dropped, its CPU and throttling).
- **Scenario:** per scenario, or several to compare: the services, the CPU, throttling and memory of each container, the circuit breaker, and the packets dropped per node.
- **Isolation (E3):** the CPU that the noisy neighbor uses and how often its limit stops it, how long each container of the shop waits for a CPU, what the user notices, whether k6 and Prometheus had to wait too, and the packets that the NetworkPolicies drop, the intruder's among them.

## Export before destroying

```sh
python3 observability/export.py --since 2h --out results/<session>
python3 observability/export.py --start 2026-12-01T13:00:00Z --end 2026-12-01T15:00:00Z --namespace boutique-c --out <dir>
```

One CSV per rule (`time`, `unix`, one column per label, `value`), every 15 s, and a `manifest.json` with the range and how many series each query gave; the rules of k6 among them. Prometheus keeps 7 days in an `emptyDir` of its pod: a restart of the pod, an eviction or a `terraform destroy` take them with it, so the export runs after each session, before anything else. The exact numbers of each run of k6, its summary and the witness's page loads, are not in Prometheus, nor is when its fault started, nor whether an intruder got in: `k6/run.sh` writes them to `results/<run>/` ([`k6/README.md`](../k6/README.md#run)).

**What it costs a session.** The series of the pods of a scenario stay in the memory of Prometheus for two or three hours after they are gone, and the campaign deploys one for each run: ~2,500 series a scenario under load, since only those that something reads are kept (~23,000 before, and ~1,030 MiB after eight deployments in two hours; [`docs/notas/argocd.md`](../docs/notas/argocd.md)). `prometheus_tsdb_head_series` is how many it holds.
