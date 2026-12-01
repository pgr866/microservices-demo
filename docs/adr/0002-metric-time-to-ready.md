# 0002. Custom metric: time from a pod's creation to ready

- Status: Accepted
- Date: 2026-12-01

## Context

The tutor asked for two or three metrics that don't come by default with kube-state-metrics, each tied to a hypothesis and obtained without instrumenting the code. H4 measures the recovery after a pod is killed (E2) twice: until the new pod is ready (Kubernetes' view), and until the user who watches is served again (k6's view, Task 12). H4a expects the resilience factor to shorten it; H4b measures, without assuming it is zero, what the security factor adds.

kube-state-metrics gives the state of each pod, `kube_pod_status_ready`, sampled at each scrape: with a scrape every 15 s, a pod that is ready 3 s after the kill shows as ready up to 15 s later. A recovery of 3-4 s can't be read at that resolution. kube-state-metrics also gives two timestamps of each pod, taken from the pod itself: when it was created (`kube_pod_created`) and when its `Ready` condition last turned true (`kube_pod_status_ready_time`).

## Decision

A recording rule, `namespace_deployment_pod:time_to_ready:seconds` ([`observability/rules.yaml`](../../observability/rules.yaml)): for each pod, the time it became ready minus the time it was created, with its namespace (the scenario) and its Deployment, taken from its name.

After a pod-kill, the ReplicaSet creates the replacement within milliseconds, so the creation of the new pod marks the kill, and the metric is the first MTTR. Measured in kind on 2026-12-01: the catalog of scenario B, killed with the load and the watch pod running, was ready 4 s after it was created; the watch pod saw 4.4 s of 503 (the time until it was ready plus the time until `frontend` called it again).

## Consequences

- To the second: both timestamps are whole seconds, whatever the scrape interval. A difference of less than a second between scenarios (H4b) isn't visible here: the time the admission adds is read from the API server (`apiserver:pod_create_duration_seconds:mean_rate1m` and the webhook rule, in milliseconds).
- Every new pod gets one series for as long as it exists, so the export reads it from the recorded series, which stay after the namespace is deleted.
- It leaves out the milliseconds from the kill to the creation of the new pod, and everything after the pod is ready: the second MTTR, from k6, covers those.
- It depends on the `Ready` condition only: a pod that turns ready, then not, then ready again keeps the last time. The campaign kills once per run.
- The name of the Deployment comes from the pod's name (`<deployment>-<hash>-<suffix>`): a bare pod (the watch, the intruder) gets no Deployment label.

The other two custom metrics: [0003](0003-metric-throttled-periods.md) and [0004](0004-metric-circuit-breaker-ejections.md).
