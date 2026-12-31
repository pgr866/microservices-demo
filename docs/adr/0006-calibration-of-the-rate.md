# 0006. The rate of the campaign: 60 % of the saturation of scenario A

- Status: Accepted
- Date: 2026-12-01

## Context

Every run of the campaign loads the shop at a constant arrival rate, the same in the four scenarios ([the design](../experiment.md)): the scenarios are compared under the same load, and the load is the one condition the experiment holds still. The rate has to be high enough to make the shop work, so that the cost of the security factor (H1) and a noisy neighbor (H3) show, and low enough that the shop isn't saturated: a saturated shop queues its requests, its latency depends on the queue more than on the scenario, and small differences between runs grow large. AGENTS.md set it at ~60 % of the saturation of scenario A, calibrated in AKS, not in kind, where the five nodes share one machine.

Saturation needs a definition fixed before measuring, or the number is chosen after seeing it. A shop under more load than it can serve doesn't fail at once: its latency grows first, as requests wait for each other, then its requests start failing when they reach frontend's deadline (5 s). And the measurement itself can saturate first: a load generator short of CPU or of virtual users sends less than asked, or measures its own delay (fault 36).

## Decision

**The method:** `k6/calibrate.js`, the load of the campaign (same mix of pages) against scenario A, at a rate that goes up in steps of 20 page loads a second from 20, 2 min each; the first 30 s of each step are left out while the shop adjusts. It stops at the first step that doesn't hold.

**A step holds if**, over its last 90 s:

1. less than 1 % of the requests failed;
2. the p95 of the requests is at most twice that of the first step: the shop answers about as fast as when idle, instead of queueing;
3. k6 sent the rate asked, with no iteration dropped. If it didn't, with the shop still answering, the step measured k6, and the calibration isn't valid.

**Saturation** is the last step that held, from the first one on. **The rate of the campaign** is 60 % of it, rounded down to a whole page load a second, and stays fixed for both sessions of the campaign.

**Checked with Prometheus on each step** (the dashboard of the witness and `observability/rules.yaml`): that k6 used well under its CPU and wasn't throttled; that the shop's CPU stopped growing at the knee, and which container did; and, in AKS, that the node of `carga` and the nodes of `app` weren't full.

**Why 60 %.** With requests that arrive at random, the time a request waits grows like u / (1 − u) with the share u of the busiest part that is in use: 1.5 at 60 %, 4 at 80 %, 9 at 90 %. At 60 % the latency is still flat, and stays so when a run, a session or a scenario costs a little more (another VM, another day; the limits and admission of B and D). In E2, after a kill, the surviving replica of C and D carries all the calls of its service, as the single replica of A did: still at 60 % of what A could take. And a noisy neighbor (E3) has room to show as interference, not as saturation.

## Consequences

- Measured in kind on 2026-12-01 (see [`docs/notes/load.md`](../notes/load.md)): the p95 went from 33 ms at 20 page loads a second to 43 ms at 100, 61 ms at 120 and 86 ms at 140; no request failed up to 220, and k6 dropped none. Saturation 120, campaign 72, in kind. Only the method counts: in AKS it runs as it is, in the second session, before the campaign.
- In kind, what saturated was the Istio proxy of frontend, not the machine (2 of its 8 CPU idle) nor k6 (0.19 of its CPU): with a CPU limit of 1, Envoy runs a single worker thread, which reached ~0.9 of a CPU without being throttled (fault 38). The same proxy and limit are in the four scenarios, so the comparison holds; the rate of the campaign depends on it, and AKS says whether it saturates there too.
- The criterion is on latency first: the shop saturated without a single failure, its latency growing until frontend's deadline.
- `STOP=false` runs every step without stopping: the load in steps of E1.
