# 0003. Custom metric: share of periods throttled by the CPU limit

- Status: Accepted
- Date: 2026-12-01

## Context

The security factor puts CPU limits on every container of the shop (B and D); A and C have none. H1 expects the security factor not to degrade the latency much, and allows a rejection that comes from the limits: a limit set too low throttles the container, and its requests wait (fault 7: `frontend` at 50 page loads a second, throttled in 92 % of its periods with a limit of 200m, slowest pages from 12 to ~80 ms). H3 expects the limits to keep a noisy neighbor from slowing the user down: the neighbor gets throttled instead.

cAdvisor, in the kubelet of each node, counts for each container the periods of 100 ms in which it ran (`container_cpu_cfs_periods_total`) and those in which its limit stopped it (`container_cpu_cfs_throttled_periods_total`), both since the container started. Neither says, on its own, how much a container was throttled, and a container without a CPU limit has neither: in A and C, a query of throttling has no series for the apps, and a comparison of A with B would leave A out without any error.

## Decision

A recording rule, `namespace_pod_container:cpu_throttled_periods:ratio_rate1m` ([`observability/rules.yaml`](../../observability/rules.yaml)): for each container, the share of its periods of the last minute in which the limit stopped it, from 0 to 1. A container without a limit, or idle, gets 0 instead of nothing or 0/0, so that the four scenarios always have the same containers.

Measured in kind on 2026-12-01, at 20 page loads a second: 0.2 % for the app of `frontend` in B (limit 200m), 0 in C (no limit, filled with 0); the Istio proxy has its own limit (1 CPU) in the four scenarios, and its own value.

## Consequences

- It tells whether a difference in latency between A and B comes from the cost of the security factor or from a limit set too low; the requests and limits of the campaign are sized with the rate of the campaign (Task 8), and this metric checks them.
- In H3 it shows the limit working on the neighbor (its share high) and not on the user's containers.
- Over a minute: a throttling of a few seconds is diluted. The note of the resources block reads the raw counters for shorter tests.
- The proxy and the app are separate containers: the rule keeps them apart (`container="istio-proxy"`, `container="server"`).

The other two custom metrics: [0002](0002-metric-time-to-ready.md) and [0004](0004-metric-circuit-breaker-ejections.md).
