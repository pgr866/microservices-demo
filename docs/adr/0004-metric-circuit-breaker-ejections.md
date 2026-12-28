# 0004. Custom metric: replicas ejected by the circuit breaker

- Status: Accepted
- Date: 2026-12-01

## Context

H4c expects the circuit breaker of the mesh to cut the errors during a gray failure (E2b): a replica that stays ready, so Kubernetes keeps sending it traffic, but fails the requests of its callers. It is tested with scenario C against C′, the same without the circuit breaker. The errors come from k6 and from the proxies (`namespace_service:istio_requests_failed:increase1m`); what explains them is whether, and when, the proxy of each caller ejected the bad replica. Kubernetes never sees it: the replica stays ready and in the Service.

Envoy counts it in each client's proxy: `envoy_cluster_outlier_detection_ejections_active`, the replicas of each service that the proxy has ejected now, and `envoy_cluster_outlier_detection_ejections_enforced_total`, the ejections since it started. Istio drops both by default; [`values/istiod-values.yaml`](../../values/istiod-values.yaml) keeps them. They come per proxy and per outbound cluster (`outbound|3550||productcatalogservice.<namespace>.svc.cluster.local`), so a question as simple as "was a replica of the catalog out in C at that moment?" needs every client's proxy and the name of the service out of the cluster.

## Decision

Two recording rules ([`observability/rules.yaml`](../../observability/rules.yaml)), per scenario and service:

- `namespace_service:outlier_ejections_active:max`: the most replicas that any one client's proxy has ejected now.
- `namespace_service:outlier_ejections_enforced:increase1m`: the ejections of the last minute, summed over the clients: each one ejects on its own.

Measured in kind on 2026-12-01, in C with the load and the watch pod, and one replica of the catalog refusing its callers for 80 s: one replica ejected while Kubernetes had it ready, and 8 ejections, two by each of the four clients' proxies (the two of `frontend` and the two of `recommendationservice`), each after 30 s out and five more failures. In B and C′ they are 0, not missing, so the comparison of C with C′ always has both. The proxies don't give that 0: Envoy only has these counters for a service with a circuit breaker, and here it had looked otherwise because C was up at the same time. With one scenario at a time, as in the pilot of 2026-12-03, the rules came back empty in A, B and C′, and since then they give 0 to every service that is called.

## Consequences

- It explains the errors of E2b: when the bad replica went out, how long it stayed out, and whether it came back to fail again.
- The proxies count it, not the replica: with two callers of the catalog, two series to add up. A new client pod starts its counters at 0.
- The active ejections are a value sampled every 15 s: an ejection shorter than that can be missed; the count of ejections is not.
- In A0, without the mesh, neither exists: E2b doesn't run there.

The other two custom metrics: [0002](0002-metric-time-to-ready.md) and [0003](0003-metric-throttled-periods.md).
