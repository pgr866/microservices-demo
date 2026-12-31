# Loading the shop: k6, the user who watches, and the calibration

The first block of Task 12: the load of the experiment and the user who watches (usuario testigo) in [k6](https://k6.io), k6 inside the cluster as Jobs of its own, its metrics in Prometheus, the second recovery time, and the calibration of the rate of the campaign tried out in kind. Everything was done on the kind cluster on 2026-12-01, with Istio ([`kind/`](../../kind/README.md#versions)), against scenario A (steps 1 to 4) and B and D with Kyverno (the validation). The faults provoked are in the [fault catalog](../fault-catalog.md) (35 to 38); the decisions on the second recovery time and the calibration, in [ADR 0005](../adr/0005-metric-time-to-served-again.md) and [ADR 0006](../adr/0006-calibration-of-the-rate.md); the commands, in [`k6/README.md`](../../k6/README.md). This note keeps the model, the measurements and what they mean for the experiment.

## What it is

**k6, a virtual user, an iteration.** k6 runs a script written in JavaScript: its default function is one iteration (here, a page load of the load, or a purchase of the witness), and a virtual user (VU) is a copy of the script that runs one iteration at a time, with its own cookies. A k6 scenario says how iterations are started: by whom and at what pace, for how long. Its executor decides the model.

**Open and closed models.** With a constant arrival rate (`constant-arrival-rate`), k6 starts so many iterations a second whatever the shop does, and takes a free VU for each: users arrive on their own, as on a real shop, and when it slows down they pile up. With fixed VUs (`constant-vus`), each one asks for a page, waits for it, and only then asks for the next: when the shop hangs they all wait, and stop asking. The first is an open model, the second a closed one.

**Coordinated omission.** A closed model only measures the shop at the moments it can ask, and the moments the shop hangs are those it can't: the load generator coordinates with the system it measures, and leaves the worst moments out of its numbers. The latency looks best precisely when the shop is failing.

**A percentile.** The p95 is the time under which 95 % of the requests fell: the slowest pages but the last 5 %. It can't be added or averaged: the p95 of two groups of requests isn't the mean of their p95s. It is computed from all the requests, or from a histogram, a count of requests per bucket of time, which can be added.

**Saturation.** A shop serves requests with some part, a CPU or a thread, that can only do so much a second. While the arrivals stay below that, each request waits little; as they approach it, requests wait for each other, and the latency grows ever faster, before any fails. The knee of that curve is the saturation; the rate of the campaign is set well below it.

**Push instead of scrape.** Prometheus reads (scrapes) each target every 15 s. A run of k6 is a process that ends: k6 pushes its metrics to Prometheus every 5 s instead (remote write), each sample with the time k6 took it.

**The two recovery times.** The first, until the pod that replaces a killed one is ready, is Kubernetes' view (ADR 0002). The second, until the user who watches is served as before the fault, is the user's (ADR 0005). Their difference is a result: a ready pod doesn't mean a served user, nor a pod being replaced a user who notices.

## The load and the witness (decided)

- **The load** ([`k6/load.js`](../../k6/load.js)) asks for `RATE` page loads a second at a constant arrival rate. Each page load is picked by weight: home 20 %, a product 45 %, the cart 10 %, adding to the cart 15 %, the currency 5 %, an order 5 %; between them, the ten services. Each VU keeps its cookies, as a returning user with a session, a currency and a cart, and only orders with something in the cart. From the pages and forms of [`e2e/lib/shop.js`](../../e2e/lib/shop.js), imported, not copied.
- **The witness** ([`k6/witness.js`](../../k6/witness.js)) is a new user every 0.5 s who goes through the home page, a product, adding it to the cart and placing the order, and stops at the first page that fails, as a person would. An open model too, so that it doesn't wait for the shop either. In a pod of its own: if the load generator ran short, the witness still measures what a user lives through. It writes one line per page load: when, how long, the answer.
- **Warm-up, then measurement:** two k6 scenarios one after the other, so that the summary of the measurement leaves the warm-up out.
- **Every request waits up to 10 s**, twice frontend's deadline: the cut is always the shop's (504), never k6's. **No retries:** k6 never retries a request, nor an arrival-rate executor an iteration; Istio's retries are off in the whole mesh.
- **kind/watch and kind/load,** the pods with which faults 1 to 34 were measured, stayed as lab tools until 2026-12-22, when they were deleted. The campaign uses `k6/`.

## k6 in the cluster (decided)

- **A Job per role and run** ([`k6/job.yaml`](../../k6/job.yaml)), in the namespace `k6`, on the `carga` pool, against `frontend.<scenario>.svc.cluster.local`. A Job, not a bare pod: the outcome stays after the pod is gone; not retried: a run that failed is a result. k6 Operator isn't needed.
- **In the mesh, under restricted Pod Security,** with a NetworkPolicy of its own: out to the DNS, `istiod`, the frontend of the scenarios on 8082 and Prometheus on 9090; in, only Prometheus on 15090. From its own namespace, k6 reached B and D through their NetworkPolicies, mTLS `STRICT` and `AuthorizationPolicy`: `frontend` lets any identity of the mesh in.
- **Fixed resources:** 1 CPU and 1 GiB for the load, 0.25 CPU and 256 MiB for the witness. At 50 page loads a second the load used 0.06 CPU; at 220, 0.19. It reserved all that it might use until AKS had to fit in three machines; now, 0.25 and 0.1 CPU ([ADR 0017](../adr/0017-three-machines-in-aks.md)).
- **Every VU of a stall created up front:** rate × (10 s × requests per iteration + 1), so that none is created during a run (fault 36). The 10 s are what k6 waits: it was the 5 s of `frontend` until a `frontend` without CPU didn't cut (fault 75).
- **[`k6/run.sh`](../../k6/run.sh)** creates the Jobs of a run, waits for them, keeps each log and how each k6 ended, and [`k6/collect.py`](../../k6/collect.py) splits each log into the exact summary of k6 and the witness's page loads, in `results/<run>/`, and says when a run is not valid (iterations dropped).
- **At rest, the namespace `k6` stays,** with its NetworkPolicy and scripts and no Job, as `monitoring`: a tool of the cluster that doesn't touch the shop. In AKS, Argo CD would keep it, and the pipeline of the experiment creates the Jobs.

## k6 in Prometheus (decided)

- **Remote write:** Prometheus accepts series pushed to it ([`values/prometheus-values.yaml`](../../values/prometheus-values.yaml)), and k6 pushes every 5 s, labeled with the scenario under test (`namespace`), the run and the role. Two k6 processes without a label of their own would push the same series and overwrite each other.
- **The latency as a native histogram** (`K6_FEATURES=native-histograms`): buckets ~9 % apart, which Prometheus adds per scenario and run before computing a percentile, over any window. A p95 of 31 ms where k6's summary says 30.9; the proxy's buckets only say "between 25 and 50". Not the percentiles k6 computes itself, which can't be added (fault 37).
- **Failures from the counter of requests,** by `expected_response`, counted as the value now minus a minute ago, a missing series counting as 0 (fault 34); not from k6's own rate of failed requests, kept per answer code.
- **Recording rules** for what k6 measured (requests, failures, p50 and p95, iterations started and dropped, failed purchases), and the rules of the witness now read its own proxy (canonical service `witness`), so that the dashboard of the witness shows both sides of the same requests, and whether the load generator sent what it was asked. Since 23 December 2026, only the side of k6 stays, and neither the iterations started nor the failed purchases: they said the same as the failed pages.
- **Nothing lost on the way:** in a run of the load and the witness, the counters in Prometheus held the same 997 and 405 requests as the summaries of k6. When a run ends, k6 marks its series as ended, and they stop showing their last value.
- **Where each number comes from:** the exact numbers of a run, from its summary; the series over time, from Prometheus; the second recovery time, from the witness's own record.

## The two recovery times (decided, ADR 0005)

The second recovery time ends at the first moment after the fault from which every window of 10 s within the next 30 s is at least as good as the worst window of 10 s of the minute before the fault, as the share of the witness's page loads that worked. [`k6/mttr.py`](../../k6/mttr.py) computes it from the witness's record, to the millisecond, and the first from the new pod's own timestamps, with the same origin, the fault.

- **A, one replica, at 72 page loads a second:** the new pod ready 2 s after the pod-kill; the witness failed from 0.2 to 2.6 s and was served again at 3.1 s (6 failed purchases).
- **B, one replica, at 20:** the new pod ready at 4 s; the witness served again at 4.5 and 4.9 s, in two runs (9 failed purchases each).
- **D, two replicas, at 20:** the new pod ready at 5 s; the witness never noticed: 0 s, twice.
- **A frozen catalog (10 s) in A:** no new pod, and the witness served again at 9.5 s.

## Saturation and the calibration (decided, ADR 0006)

[`k6/calibrate.js`](../../k6/calibrate.js) raises the load of the campaign against scenario A in steps of 20 page loads a second, 2 min each, the first 30 s left out, until a step fails: 1 % of the requests failed, a p95 over twice that of the first step, or k6 dropping iterations with the shop answering. The rate of the campaign is 60 % of the last step held: the latency is still flat there, and stays so when a run costs a little more.

In kind, A held up to 120 page loads a second: a p95 of 33 ms at 20, 43 ms at 100 and 61 ms at 120; at 140, 86 ms, over twice 33. Then 124 ms at 160, 265 ms at 200, 422 ms at 220, and over 1 s at 240, where the run stopped. Not one request failed and k6 dropped no iteration: the shop saturated by slowing down, long before a failure. Campaign rate in kind: 72. The number means nothing outside kind; the method is what was tried.

**What saturated, and what didn't:**

- **Not k6:** at most 0.19 of its CPU, throttled in ≤ 1 % of its periods, no iteration dropped.
- **Not the machine:** 6 of its 8 CPU in use at 220, though the time its processes waited for CPU rose from 3 % to 31 %.
- **The proxy of frontend.** Every page comes in through it and every call of frontend to the other services goes out through it, ~10 per page. Its CPU grew with the rate up to ~0.7 at 120 and stopped near 0.9 at 220, while the latency of frontend seen by that proxy went from 17 to 275 ms and that of the services behind it hardly moved. With a CPU limit of 1, Envoy runs one worker thread, and a thread can't use more than one CPU: nothing was throttled, nothing was at its limit, and nothing said so (fault 38). Given two threads, it reached its limit of 1 CPU and was throttled in 76 % of its periods instead, and the knee hardly moved: a p95 of 62 ms at 140.

The proxy of frontend and its limit are the same in the four scenarios, so the comparison holds, and the rate of the campaign depends on them. The calibration in AKS says what saturates there, with VMs of 2 CPU in `app`.

## What it costs

- **k6:** 0.02 to 0.19 CPU for 20 to 220 page loads a second, its proxy as much again; ~0.7 MiB per VU created (223 MiB for 300).
- **Prometheus:** a run of the load and the witness adds ~250 to 340 series, whatever the rate (their labels don't depend on it); a calibration, ~1,800, a set per step. With scenario A at 72 page loads a second, the shop by hand and k6, Prometheus took ~406 MiB of its 1.5 GiB, 1,756 samples a second, 0.02 CPU.
- **15 s between scrapes is enough (decided):** a counter loses no request between two scrapes, so every count is exact (below); the series of the proxies and of k6 don't grow with the rate; and what needs the second, the two recovery times, comes from timestamps (the pod's, the witness's), not from samples. cAdvisor refreshes the CPU every 10-15 s anyway.

## How it fails

| Event | What happened | Why |
|---|---|---|
| A freeze of 10 s measured with fixed users (fault 35) | p95 49 ms and 59 failed pages; at a constant rate, 1,002 ms and 157 | The fixed users waited with the shop and stopped asking |
| The same with a pod-kill (fault 35) | The same for both: 61 and 60 failed, p95 38 and 41 ms | The 503s came at once; nobody waited |
| k6 with 0.1 CPU (fault 36) | p99 from 38 to 101 ms, no warning, 0 dropped | k6 read the answers late and counted its wait as the shop's |
| k6 with one VU (fault 36) | 45 % of the page loads never sent; the shop looked faster | One VU, one page at a time; only k6's log said so |
| VUs created during a freeze (fault 36) | 13 page loads dropped | Creating a VU takes longer than the gap between two iterations |
| The calibration with every VU of a stall at 300 (fault 36) | k6 killed for lack of memory in 5 s, no summary | 2,100 VUs, ~1.5 GiB, over its 1 GiB |
| k6's own percentiles in Prometheus (fault 37) | Averaged to 28 ms for 37, then 668 ms to the end for 37 | One per answer code, each since the run started |
| A saturated by one thread of a proxy (fault 38) | p95 from 33 to 422 ms; no throttling, CPU under its limit | Envoy's single worker thread, near one CPU |
| The proxy's failures of a witness that never failed | Empty, where k6 said 0 | The series of a failure only exists after the first one: the rule now gives 0 |

Four lessons come out of it:

1. **Measure at the rate asked, not at the rate the system allows.** A closed model, a generator short of CPU, of VUs or of memory, each sends less or later than asked, and the shop looks better for it. Check that k6 sent what it was asked: its dropped iterations, its CPU, and how it ended.
2. **A percentile is computed, never combined.** From all the requests (the summary) or from added buckets (the native histogram); never an average of percentiles, over pages, runs or scenarios.
3. **Saturation shows as latency first, and not always where the CPU is.** The criterion is on latency; and the part that saturates may be a single thread at 0.9 of a CPU, never throttled.
4. **Where a count must be 0, write 0.** A missing failure series is not "no data".

## The validation in kind

B and D at once, each with the load at 20 page loads a second and the witness, 1 min of warm-up and 4 of measurement, and a pod-kill of the catalog in each, a minute apart; twice, the second time after giving the proxy's rule of the witness a 0.

- **The same number from every source.** In B, the witness's failed page loads after the kill, both times: 9 in its own record, 9 in its summary, 9 in the rule of k6 and 9 in that of its proxy, 9 through Grafana's queries and 9 in the CSV of `observability/export.py`; the load's failed requests, 82 of 5,796 and 89 of 5,825, the same in its summary and in its counters in Prometheus. In D, 0 for the witness in every source the second time (the first, the proxy's rule came back empty instead of 0: fixed), and 0 and 1 failed request of the load.
- **The two recovery times apart.** In B, the new pod ready at 4 s both times and the witness served again at 4.5 and 4.9 s; in D, the new pod at 5 s both times and the witness never touched.
- **No iteration dropped**, and k6 reached both scenarios from its namespace, through their whole security factor.

**Warm-up and duration (decided):** 1 min of warm-up (3 min since the pilot, which found that a service with a CPU limit stops for a moment after its ten thousandth call: [ADR 0013](../adr/0013-the-warm-up.md)) and 5 of measurement, with the fault at minute 2 of the measurement. Right after a scenario is deployed, the witness saw a p95 of 138 ms in its first 15 s, ~51 ms until the minute and ~46 ms after it: a minute covers it. Five minutes leave 2 before the fault, for the baseline of the second recovery time (60 s), and 3 after it, for a gray failure of 90 s, its recovery and the 30 s that it has to hold; at 72 page loads a second, ~21,600 page loads per run. With the deployment and its deletion, ~8 min per run.

## What it means for the experiment

- **H1** gets the exact latency of the user from the summaries of the load and the witness, at the same rate in the four scenarios; and the check that k6 sent it.
- **H3** gets the witness's p95 next to the throttling of each container, with the witness in a pod of its own, which a neighbor on the shop's nodes can't slow down.
- **H4** gets both recovery times from the same fault, the second to the half second, and the failed pages and purchases of the user, the same in k6, its proxy, the dashboards and the export.
- **E1** runs the calibration's steps without stopping, below saturation.
- The rate of the campaign comes from the calibration in AKS, by the criterion of ADR 0006, fixed before.

## Pending

- **AKS** (done on 29 December 2026): 48 page loads a second, since what saturates at 90 is the node of `frontend`, and with that rate the requests and limits of the campaign ([ADR 0043](../adr/0043-the-rate-and-the-limits-of-the-campaign.md)). k6 used at most 0.12 of its one CPU and 439 MiB of its 1 GiB for the load, and 0.02 CPU and 91 MiB for the witness, on the machine of `carga`.
- **Chaos Mesh** (done): the fault at minute 2 of the measurement, its start as the origin of both recovery times ([chaos.md](chaos.md)).
- **The pipeline of the experiment** (Task 12): the whole campaign in a row is one command ([pilot.md](pilot.md)); the pipeline launches it, with its results as artifacts.
- **Argo CD** (Task 13, done) keeps the namespace `k6` and the remote write of Prometheus; `run.sh` no longer applies them ([argocd.md](argocd.md)).
