# The design of the experiment

What is measured, how, and what is fixed. How each thing was tried is in the [notes](notes/README.md); why it is so, in the [ADRs](adr/README.md).

## Factors (a 2×2 design)

| | Resilience OFF | Resilience ON |
|---|---|---|
| **Security OFF** | **A** base | **C** resilience |
| **Security ON** | **B** security | **D** both |

Each factor is a *component* of Kustomize; each scenario, an overlay with its namespace (`boutique-a`, `-b`, `-c`, `-d`). Two variants: **A0**, A without the mesh, only in E1 (it says what the mesh itself costs); and **C′**, C without the circuit breaker, only in E2b (without it, H4c can't be tested).

- **The mesh (Istio) is in the 4** (a requirement of the thesis), the same in all: if it were only in C and D, its latency would be taken for the resilience. Without retries (they would hide the faults), 1 s to open a connection and 1 s per call to the catalog (that way the proxy gives up before `frontend`, and the circuit breaker counts it; fault 20).
- **Security (B and D):** Pod Security `restricted`; NetworkPolicies that close everything and open who calls whom; requests and limits per service, a `LimitRange` and a quota; seccomp; no token of the API; Kyverno (requests and limits, images by digest, no token, and the signature of the CD on every image of the pod), always with `Deny` and `failurePolicy: Fail`; mTLS `STRICT` and `AuthorizationPolicy` by identity. Istio already encrypts in the 4: `STRICT` adds refusing whoever isn't in the mesh.
- **Resilience (C and D):** 2 replicas of the ten services without state (`redis-cart` stays at 1: with 2 the carts would be split), spread by node; PDBs with `minAvailable: 1`; a `startupProbe` every second; a `preStop` pause of 5 s; and the circuit breaker of the catalog (out after 5 failures in a row, 30 s the first time, never more than half).
- **In A and C the app has no requests or limits.** Without that, the experiment of the noisy neighbor makes no sense. Those of the proxy are the same in the 4.
- **The quota is identical in B and D,** for 2 replicas, with the proxies inside and room for one more pod per Deployment (with a quota that just fits, a replacement waits for the old one to finish, and H4b would measure that).
- **The same images in the 4** during the whole experiment.

## Hypotheses

The numbers are those of the pilot in `kind` ([note](notes/pilot.md)): they say that it can be measured, not what will come out in AKS.

- **H1: security doesn't relevantly degrade the latency or the consumption.** The number (ADR 0012): the p95 of E1 at the rate of the campaign and the CPU per page, B / A and D / C within each round, with an equivalence test and a margin of ±10 %. A null result is valid. Pilot: p95 1.02-1.07; with the warm-up of 3 min, 1.00. **A limit set wrong looks like the cost of the security** (fault 58).
- **H2: security blocks 100 % of the lateral movement.** An unauthorized pod reads the carts in Redis in A and C (40 of 40) and doesn't in B and D (0 of 40), stopped by the NetworkPolicy. Whoever can create pods with the identity of `cartservice` gets through: the boundary is RBAC, and it goes in the limitations.
- **H3: limits and quotas mitigate the noisy neighbor.** The number (ADR 0010): how many times slower the slowest pages of the witness (p95) are while the neighbor lasts than in the 2 min before, in the same run. Pilot: A 5.6-8.5; C 3.9-5.6; B and D, 1.00-1.05.
- **H4:** (a) **resilience reduces the recovery time (MTTR) and the errors;** (b) **what security adds when a pod is created again is measured, not taken as zero:** what Kyverno takes with the new pod (ADR 0022 and 0025), 0 in A and C, milliseconds in `kind`, and 4-6 s if that copy of Kyverno hasn't seen the image, which in AKS, with 3 copies, can happen: it is measured as it is (ADR 0029); (c) **the circuit breaker reduces the errors during a gray failure** (C against C′).

## Experiments

- **E1, performance:** three steps of 2 min, at half, once and one and a half times the rate of the campaign, in A0, A, B, C and D. The one in the middle is compared.
- **E2, fault:** `pod-kill` of Chaos Mesh with `gracePeriod: 0` on `productcatalogservice` ([reasons](notes/resilience.md)): only a new pod goes through the admission, and that of the catalog starts at once, so Kubernetes is measured and not the service.
- **E2b, gray failure:** for 90 s, a replica of the catalog and those that call it don't hear each other, and Kubernetes sees it healthy. What counts is the share of purchases of the witness that fail while it lasts (ADR 0007). `kind`: 100 % in A and B, 81-88 % in C′, 8-12 % in C, 13-16 % in D.
- **E3, isolation:** the intruder (H2), without a load, with a control that does have to get in and someone who signs each «no» (fault 49); and the noisy neighbor (H3), `stress-ng` with one thread per CPU for 2 min next to a pod of `frontend`, which reserves 200m and says no limit: the `LimitRange` of B and D sets it, and it is the only thing that changes (ADR 0009).

## Method

- **Load:** k6 at a constant rate (with fixed users the latency is underestimated, fault 35), at ~60 % of the saturation of A calibrated in AKS (ADR 0006), the same in the 4. A **witness** apart comes in, looks at a product, adds it and buys every 0.5 s.
- **k6 runs inside the cluster,** in its namespace, in the mesh and in the `carga` pool, and calls the Service of `frontend`, never the public entrance. A run with dropped iterations isn't valid (fault 36).
- **A run:** 3 min of warm-up (ADR 0013), 5 of measurement and the fault at minute 2. The scenario is deployed from scratch before and deleted after; **only the one being measured exists** (ADR 0008).
- **Two MTTR, from the moment when Chaos Mesh acted:** until the new pod is ready (ADR 0002) and until the witness is served again as before (ADR 0005).
- **5 rounds (3 + 2 in two sessions), the 4 scenarios in each one.** The order comes from a seed and every second round goes backwards (ADR 0011). With 3 rounds no test can come out.
- **A run is only repeated if it isn't valid, never because of its number** (ADR 0011 and 0036): it didn't finish, k6 didn't send everything or Prometheus doesn't have its CPU. Three attempts at most, and all are kept.
- **The analysis, fixed before measuring** (ADR 0032 and 0037, [note](notes/analysis.md)): H1, TOST paired by round; H2, H3, H4a and H4c, exact Mann-Whitney; Holm within each hypothesis; H4b, described. The comparisons are B-A and D-C, C-A and D-B, and C-C′: each one more makes the others dearer.
- **The campaign is frozen in a `git tag`,** without production, and measures nothing that isn't that commit. It is launched from GitHub, a job approved for each round (`experiment.yaml`, ~3 h 35 min each), and what is measured is kept in the storage of the state of Terraform. Plan B, the same command from the laptop.
- **Fixed and the same in the 4:** `REQUEST_TIMEOUT` (5 s), `MAX_WORKERS`, no retries, the deadlines of the proxy, the numbers of the circuit breaker, the target service and the kind of fault.
- **Nothing that measures shares a machine with the shop** (the `app` pool, with a taint). In AKS, everything else goes on a single one, `carga`, because there are only 6 CPUs (ADR 0017).
- **No autoscaling in what is measured;** that of `frontend` is in production (ADR 0034 and 0040).

## What session 2 fixed

- **The rate: 48 pages/s,** 60 % of the 80 that A holds, and the steps of E1, 24, 48 and 72 (ADR 0043). What saturates is the machine of `frontend`, not k6.
- **The requests, the limits and the quota of B and D** (ADR 0043). No container throttled in more than 1 % of its periods.
- **The plan of the campaign,** [`campaign/campaign.toml`](../campaign/campaign.toml): 117 runs, 17 h; in AKS each hour of the plan takes about 4 min more.
- **Each image is signed only once** (ADR 0044): those of third parties had 30 signatures, and Kyverno refused their pods (fault 74). The images in `main` are those signed on 29 December 2026 (PR 84), tried in `kind`.
- **The noisy neighbor, at the rate of the campaign, brings the shop down in A** (fault 75): between 62 and 75 % of the pages of the witness fail and there is no p95, so it counts as worse than any other (ADR 0032). In C, 22 times slower; in D, 1.08. With one run of each, and B not measured.
