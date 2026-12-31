# Measuring the cluster: node pools, Prometheus and Grafana

The first block of Task 14: the kind cluster in the three node pools of AKS, Prometheus and Grafana on the pool of the tools, what each of them reads without instrumenting the code, the queries of each hypothesis, the three custom metrics, the dashboards as code, and the export of the results before a cluster is destroyed. Everything was done on the kind cluster on 2026-12-01, recreated with four workers, with Istio and Kyverno ([`kind/`](../../kind/README.md#versions)), scenarios A, B and C two at a time, the watch pod and a load of 20 page loads a second. The faults provoked are in the [fault catalog](../fault-catalog.md) (32 to 34); the commands, in [`observability/README.md`](../../observability/README.md). This note keeps the model, the measurements and what they mean for the experiment.

**Gone since 23 December 2026,** though the note still tells what they said: node-exporter, which nothing read; the times of the API server, which would always be empty in AKS; and the rules that counted the witness from its own proxy, the same as k6.

## What it is

**A series, a label, a sample.** Prometheus keeps numbers over time. A series is one number that changes, named by a metric and a set of labels: `istio_requests_total{namespace="boutique-a", destination_service_name="frontend", response_code="503"}` is the count of 503 answers of `frontend` in A; another code, another series. Each sample is a value and a time. A query selects series by their labels and computes over them. `docker stats` shows the same kind of numbers, now and for one host; Prometheus keeps them, for every pod, and can compare two scenarios over the same minutes.

**A scrape.** Every 15 s Prometheus asks each target, a pod or a node that serves its numbers over HTTP (`/metrics`), for all its series at once, and stores them. It finds the targets through the API of Kubernetes, from a ServiceMonitor or a PodMonitor: which pods, which port, which path. A pod that doesn't answer gets `up` 0 for that scrape, and nothing else; a pod no monitor selects isn't a target at all.

**Counter, gauge, histogram.** A counter only grows, from the start of its process: requests served, packets dropped, CPU seconds used. A gauge goes up and down: memory in use, replicas ejected now. A histogram counts, for each edge of a set of buckets (0.5, 1, 5, 10, 25, 50, 100 ms...), how many observations fell under it, each bucket a counter. A counter alone says little (12,345 requests since some start); what matters is how fast it grows.

**A rate over a window.** So almost every query is a rate: `rate(x[1m])` takes the samples of the last minute of each series and gives how much it grew per second, handling a counter that restarts at 0 when its pod does. `increase(x[1m])` is the same per minute. A percentile comes from the rate of each bucket: `histogram_quantile(0.95, ...)` finds the bucket where 95 % of the requests of the last minute fall, and interpolates inside it. The window has to hold at least two samples, so with a scrape every 15 s every query here uses 1 minute, four samples.

**A recording rule.** A query that Prometheus runs every 15 s and stores as a series of its own, with a name: the queries of the experiment are written once, in [`observability/rules.yaml`](../../observability/rules.yaml), and the dashboards and the export read those names. A recorded series also stays after the namespace of its scenario is gone.

**A dashboard as code.** A Grafana dashboard is a JSON file: its panels, each with its query. Those of the experiment are in git, [`observability/dashboards/`](../../observability/dashboards); `kubectl apply -k observability` puts them in a ConfigMap, which Grafana mounts as files and reads again every 30 s. In the browser they are read-only: a change goes through git, like the rest of the cluster.

## The node pools

**Recreated with four workers (decided):** one `sistema`, one `carga` and two `app`, as AKS will have them (Task 7). Each is a label, `pool=<name>`, and for `carga` and `app` also a taint with the same key and value, set when each node joins ([`kind/cluster.yaml`](../../kind/cluster.yaml)). A taint keeps off every pod that doesn't tolerate it; a toleration only lets a pod in, and a `nodeSelector` sends it there: it takes both.

- **The shop goes to `app`, the shop by hand too (decided).** The toleration and the `nodeSelector` of `app` are in the base of the six overlays, one patch for every Deployment. Without them, the 11 pods of the shop by hand landed on `sistema`, next to Prometheus; with them, 6 and 5 on the two `app` nodes, and scenario C, 11 and 10, one replica of each service on each node.
- **k6 goes to `carga` (decided):** the watch, the load and the e2e Job, with the toleration and the `nodeSelector` of `carga`.
- **Everything else goes to `sistema` with no change:** Prometheus, Grafana, istiod, Kyverno, the operator of Cilium. The DaemonSets that must be on every node tolerate every taint: Cilium, `istio-cni` and node-exporter.
- **CoreDNS, on the control plane and `sistema` (decided).** They are its only candidates (it tolerates the taint of the control plane, not those of the pools), and a restart put both replicas on `sistema` (fault 32). `up.sh` spread them until 2026-12-22; now they may share a node, and a pod of the DNS deleted by hand goes to the other.
- **In kind, the pools separate the scheduling, not the CPU.** The five nodes are containers of the same machine and share its 8 CPU: a pod on `sistema` still takes CPU from the shop. What kind checks is that each pod lands where it will in AKS; the isolation itself, with a VM per pool, only comes there.

## Where each metric comes from

None of them needs a line of code in the services, and all of them are the same in the four scenarios:

- **The CPU, memory and throttling of each container:** cAdvisor, a part of the kubelet of each node, which reads the cgroups of each container. The CPU as seconds used (a counter), the throttling as periods of 100 ms run and periods stopped by the limit (two counters), the memory in use (a gauge). The proxy of Istio is a container of its own, apart from the app.
- **The state of each pod:** kube-state-metrics, which reads the API and turns each object into series: replicas ready per Deployment, and the times each pod was created and became ready.
- **The admission of a pod:** Kyverno, how long it took with each new pod, and istiod, how long it took to add its proxy, each pod of them a target of its own; and the API server, how long each whole creation took and each webhook it waited for, only where it is one (below, [after the first Azure session](#the-time-of-the-admission-after-the-first-azure-session)).
- **The packets dropped by a NetworkPolicy:** the agent of Cilium on each node, by reason and direction, with no pod or namespace. Enabled in [`values/kind/cilium-values.yaml`](../../values/kind/cilium-values.yaml); whether the managed Cilium of AKS serves it the same way, in the first Azure session.
- **The requests, errors, latency and ejections of the mesh:** the proxy of each pod. For each request, its caller, the service called, the answer and who reported it (the proxy of the caller, `source`, or that of the pod called, `destination`), and a histogram of its duration; and the counters of the circuit breaker that [`values/istiod-values.yaml`](../../values/istiod-values.yaml) keeps.
- **The latency each user saw, exactly:** k6, when its scripts exist (Task 12). Meanwhile, the user who watches is the watch pod, as its own proxy saw it.

## Only what is needed

kube-prometheus-stack brings far more than the experiment reads. Measured on the cluster with the shop alone, then trimmed ([`values/prometheus-values.yaml`](../../values/prometheus-values.yaml)):

- **Off (decided):** Alertmanager, until the SLOs; the chart's ~150 rules and ~30 dashboards; the scrapes of etcd, the scheduler and the controller manager, which AKS manages out of reach (so nothing measured depends on them); kube-proxy and CoreDNS.
- **Trimmed to the series used (decided):** the API server gave ~25,000 series, half of all, and only those of the creation of a pod and its admission stay (~1,200), with when it started; istiod and Kyverno, of their ~100 and ~230, only the time of each with each pod; the kubelet's own ~10,000 go, cAdvisor and the probes stay; node-exporter keeps 69 of ~1,000 series per node, and Cilium 2 of its metrics (~5 series per node of ~1,400). From ~54,000 series to ~11,000 with the shop alone.
- **Grafana without its two sidecars (decided):** it reads the dashboards and the datasource as files, and takes a dashboard changed in git within a minute of `kubectl apply -k observability` (~1.5 min for the first one, with Grafana already running). It was killed for lack of memory at 256 MiB; with the sidecars it took ~580 MiB in all, without them and without the plugins it installs on start ~230-330 MiB, with a limit of 512 MiB.

## What it costs

With two scenarios under load (A and C, 36 proxies), the shop by hand, Istio and Kyverno:

- **Prometheus:** ~560 MiB and 0.03 CPU, 46,600 series read, 3,200 samples a second; on disk, at ~1.5 bytes a sample, ~0.4 GB a day at that pace. With B alone, ~350 MiB and 24,500 series. The proxies are half of the series (~640 each), so the campaign, one scenario at a time, stays near the lower figure. Limit 1.5 GiB (decided).
- **Grafana ~330 MiB, kube-state-metrics 30 MiB, the operator 27 MiB, node-exporter ~11 MiB per node.** Together, about 1 GiB.
- **The machine:** 3 GiB free of 13.6 with all of that. The four scenarios at once still don't fit, as before; two at a time do.
- **Kept 7 days or 2 GB, whichever first (decided):** a session of the campaign lasts a day, and its results are exported before the cluster goes.

## The queries of each hypothesis

Each one a recording rule, with the label `namespace` for the scenario, tested against a scenario running with its load:

- **Latency and errors per service (H1, H4):** the calls per second, failed calls of the last minute, their share, and the slowest calls (p95) of each service, as the proxy of each caller saw them. At 20 page loads a second, `frontend` answered with a p95 of ~48 ms in B and in C: near the edge of the bucket of 50 ms, which is all the histogram can say; the exact figure is k6's.
- **Throttling (H1, H3):** 0.2 % of the periods of the app of `frontend` in B, with its limit of 200m; 0 in C, without a limit. The proxies, with a limit of 1 CPU in the four, up to 5 % in the first minute of a new pod.
- **Recovery until ready (H4a, H4b):** 4 s for the catalog of B after a pod-kill (the watch saw 4.4 s of 503); 3 s in A (2.6 s of 503); 5 s for the new replica of C, which the user never noticed.
- **Admission of a pod (H4b):** ~50-60 ms to create a pod in the API server, ~15-39 ms of it the injection of the proxy and ~14 ms Kyverno's policies in B. The API server's metrics carry no namespace: one scenario at a time.
- **Ejections of the circuit breaker (H4c):** in C, with a replica of the catalog refusing its callers for 80 s, one replica ejected while Kubernetes kept it ready, and 8 ejections, two by each of the four clients' proxies.
- **Packets dropped (H2):** the intruder of B against `redis-cart`, 3 packets on its node for 3 attempts. A sign only: the evidence of H2 is whether the intruder got in.

## The three custom metrics (decided)

The thesis has to have two or three that kube-state-metrics doesn't give, each tied to a hypothesis, without touching the code. Each one has its ADR:

- **The seconds from a pod's creation to ready** ([ADR 0002](../adr/0002-metric-time-to-ready.md)), for the recovery (H4a, H4b): from the pod's own timestamps, to the second, where its state sampled every 15 s missed the whole outage of A (fault 34).
- **The share of periods throttled by the CPU limit** ([ADR 0003](../adr/0003-metric-throttled-periods.md)), for the cost of the limits and the noisy neighbor (H1, H3): 0 where there is no limit, so that A and C stay in the comparison.
- **The replicas ejected by the circuit breaker** ([ADR 0004](../adr/0004-metric-circuit-breaker-ejections.md)), for the gray failure (H4c): per scenario and service, out of the counters of every client's proxy.

## How it fails

| Event | What happened | Why |
|---|---|---|
| The shop with the toleration of its pool but no `nodeSelector` (fault 32) | 2 of 11 pods on the node of the tools; every Deployment `1/1`, the e2e Job green | A toleration only lets a pod in; the scheduler still chooses among every node it may use |
| node-exporter without tolerations (fault 32) | 1 node of 5 measured; the DaemonSet said 1 of 1, Prometheus 1 up, 0 down | A DaemonSet counts as desired only the nodes it can run on |
| The proxies of B behind the deny-all (fault 33) | 13 targets down, the queries of B empty with `success` | The NetworkPolicy dropped the scrape; Prometheus has no other way to say it |
| The watch and load pods of C behind their own policy (fault 33) | The failures of the user who watches, empty while it logged 503s | Their policy, written for B and D, closed every way in |
| A rate over 15 s (fault 34) | Empty | One sample in the window |
| The failures of a pod-kill, with `increase()` (fault 34) | 0 for 133 failed calls | The series of each failure is born with it, and a rate only counts what grows after the first sample |
| `rate(sum(...))` when one of two replicas dies (fault 34) | ~1,090 calls a second for ~135 | The sum drops, and the drop is taken for a restart of the counter |

Four lessons come out of it:

1. **Empty is not zero, and not an error.** A query that finds nothing answers `success`. Check that each source has its targets up, give 0 where 0 is the truth (throttling without a limit, ejections without a circuit breaker), and keep a count of the series each query gave (the manifest of the export).
2. **A failure is born as a new series.** Count failures as the value now minus the value a minute ago, a missing series counting as 0, not with `rate()`; and take the exact count of a fault from k6.
3. **Rate first, then sum; and never across scenarios.** Every rule keeps `namespace`, and sums the buckets per scenario and service before a percentile.
4. **A pool takes a toleration and a selector, and a DaemonSet that measures every node tolerates every taint.** For the second, the number of targets against the number of nodes.

## The validation in kind

A and C at once, each with its watch and its load, and a pod-kill of the catalog in each, a minute apart; then the export of those minutes and the dashboards, against the lines of the watch:

- **A, one replica:** the watch logged 25 requests with 503 over 2.6 s. The export and the dashboard of recovery: 25 failures of the user who watches, 78 failed calls to `frontend` (those 25 and those of the load), and the new pod ready 3 s after it was created.
- **C, two replicas:** the watch logged nothing but 200. The export and the dashboard: 0 failures of the user, 0 failed calls to `frontend`, and the new replica ready in 5 s.
- **Every panel of the three dashboards** returned its series through Grafana; the one of the ejections, 0 in that window, as it should.

## What it means for the experiment

- **H1 and H3** get the throttling of each container and the latency of each service, from the same source in the four scenarios; the exact latency of the user comes from k6.
- **H4** gets the first recovery to the second, and the failures of each service and of the user, counted so that a failure that is born and over within a scrape isn't lost. The second recovery, until the user is served again, needs k6.
- **H4b** gets the time that Kyverno took with each new pod, in milliseconds, one scenario at a time, in kind and in AKS; and, in kind, the whole creation and each webhook from the API server ([ADR 0022](../adr/0022-the-time-of-the-admission.md)).
- **H4c** gets the ejections of the circuit breaker next to the failures of the catalog, in C and C′.
- **H2** stays the result of the intruder test; the drops of Cilium only show that a policy acted, and where.

## The time of the admission, after the first Azure session

**The API server of AKS is two copies behind one address,** each with its own counters, and Prometheus reads whichever answers: the counter of the pods created went back 27 times in half an hour, and each time is taken for a restart. A mean across both is a number with no error and no sense (fault 59). The way out, decided ([ADR 0022](../adr/0022-the-time-of-the-admission.md)):

- **The number of H4b is what Kyverno took with the new pod,** from Kyverno itself: one target for each of its pods, three in AKS, each with its own counters, so a rate for each and then a sum is right. In A and C nobody asks it, and that is a 0, if istiod says that there was a new pod.
- **istiod's time to add the proxy, next to it,** the same in the four scenarios.
- **The API server, only where it is one.** Its rules say nothing where the one that answers started at another time more than once in half an hour; a counter that goes back isn't enough of a sign, since it only does if pods were created in between.
- **Prometheus keeps only those:** of istiod and Kyverno, until then kept whole and read by no one, now only the time of each with each pod; of the API server, also when it started.

**In kind, a pod-kill of the catalog in each scenario:** Kyverno 0 in A and C, 8.9 ms in B and 3.3 ms in D; istiod 11 to 25 ms in the four; the whole creation 50 to 105 ms. The API server waited 22.5 and 17.5 ms for Kyverno in B and D: what Kyverno says of itself leaves out the way there and back, and is a lower bound. All of it, milliseconds against the 3 to 5 s until the new pod is ready.

**Two lessons:** a counter of a program that runs several times behind one address is several counters, and nothing warns; and a guard has to look at the same sign as whoever checks it, or one says yes while the other is silent.

## Pending

- **k6 into Prometheus** (Task 12): the latency of each request of the user, exact, and the second recovery time. k6 runs in its own namespace in the campaign: its NetworkPolicy needs the rule for Prometheus, and its proxy the label of the mesh.
- **The memory of Prometheus at the rate of the campaign:** 245 MiB of its 3 GiB after three hours and a half of AKS, a round and the calibration among them ([the second session](azure-session.md#the-second-session)).
- **AKS** (first Azure session, done): the agent of the managed Cilium serves its metrics on 9962; the API server's metrics of admission can't be used there, and the time of the admission comes from Kyverno and istiod (below).
- **The storage of Prometheus in AKS:** an `emptyDir` here, lost with its pod; whether a disk is worth it for a session of a day, in Task 7.
- **Argo CD** (Task 13, done) installs the chart with these values and applies `observability/`. The series kept were trimmed again there, to those that something reads ([argocd.md](argocd.md)).
