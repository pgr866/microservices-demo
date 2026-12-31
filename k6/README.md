# The load of the campaign (k6)

*[Español](README.es.md)*

[k6](https://k6.io) plays the users of the shop: a load-testing tool with scripts in JavaScript. It runs inside the cluster, in a namespace of its own.

| File | What it is |
|---|---|
| [`load.js`](load.js), [`lib/mix.js`](lib/mix.js) | **The load:** `RATE` pages a second (20), however long the shop takes to answer, and how often each page is asked for |
| [`witness.js`](witness.js) | **The witness:** twice a second, a new user buys a product, and stops at the first page that fails |
| [`calibrate.js`](calibrate.js) | The load in steps: the calibration of the rate, E1 and the demo of the autoscaler |
| [`lib/run.js`](lib/run.js) | What the three share |
| [`run.sh`](run.sh), [`job.yaml`](job.yaml) | One run, and the Job that it creates for each k6 |
| [`collect.py`](collect.py) | Splits the log of each k6 into its summary and the pages of the witness |
| [`mttr.py`](mttr.py) | What a fault cost: the two recovery times, or the purchases that failed (H4) |
| [`slowdown.py`](slowdown.py) | What the noisy neighbor cost: how many times slower the pages were (H3) |
| [`namespace.yaml`](namespace.yaml), [`netpol.yaml`](netpol.yaml), [`kustomization.yaml`](kustomization.yaml) | What Argo CD keeps in the cluster: the namespace, whom k6 may talk to, and the scripts |

## How it works

- **Virtual user (VU):** a copy of the script, with its session (cookies, cart).
- **Iteration:** for the load, a page; for the witness, a whole purchase.
- **Open model (constant rate), that of the campaign:** k6 starts N pages a second however the shop is doing, as real customers do.
- **Closed model (fixed users), the one that isn't used:** each user asks for the next page when the previous one arrives. If the shop gets stuck, they all wait, stop asking, and **the worst moments aren't measured**. With the catalog frozen for 10 s, the p95 was 49 ms with fixed users and 1,002 ms at a constant rate (fault 35).
- **Job:** the object of Kubernetes for tasks that end. It creates a pod, waits until it finishes and keeps how it ended.

### The load and the witness

- **The load** is the same in the 4 scenarios. Of each 100 pages, 45 are of a product, 20 the home page, 15 adding to the cart, 10 the cart, 5 changing the currency and 5 paying: many look and few buy.
- **The witness** measures what a customer lives through, apart from the load. Every 0.5 s a user arrives who comes in, looks at a product, adds it, buys and leaves, or sooner if a page fails. It writes down each page: when it asked for it, how long it took and what it was answered. It goes in a pod of its own, so that the load doesn't slow it down.

## Run it

With the scenario up ([`argocd/`](../argocd/README.md#a-scenario)), from the root of the repository:

```sh
k6/run.sh boutique-a a-1                                     # the load and the witness
FAULT=chaos/e2-pod-kill.yaml k6/run.sh boutique-a a-2        # with a pod-kill at minute 2 of the measurement
FAULT=chaos/e2b-gray.yaml k6/run.sh boutique-a a-3           # with a gray failure of 90 s from minute 2
FAULT=isolation/e3-neighbor.yaml k6/run.sh boutique-a a-4    # with a noisy neighbor from minute 2 to 4
FAULT=isolation/e3-intruder.yaml k6/run.sh boutique-a a-5    # an intruder, without a load: ~80 s at most
RATE=50 WARMUP=30s DURATION=2m k6/run.sh boutique-c c-1      # with another rate and another length
k6/run.sh boutique-a cal-1 calibration                       # the calibration
```

`a-1` is the name of the run: whichever you like. A run is **3 min of warm-up,** which don't count, and **5 of measurement**. For a quick test, of ~3 min, with the fault one minute into the measurement:

```sh
FAULT=chaos/e2-pod-kill.yaml FAULT_AT=1m WARMUP=30s DURATION=2m k6/run.sh boutique-a test
```

`run.sh`:

1. **Checks** that no other run is going on, that the scripts in the cluster are those of this copy of the repository and that the scenario is what git says.
2. **Creates the load and the witness,** two Jobs (`load-a-1` and `witness-a-1`).
3. **Provokes the fault** at its moment ([`chaos/`](../chaos/README.md) or [`isolation/`](../isolation/README.md)).
4. **Keeps the logs, says what the fault cost** and checks again that the scenario is what git says.

It ends with code 1 and the reason (`NOT VALID`) if the fault wasn't the one asked for or if something changed the scenario. If k6 dropped iterations, it says so too: the shop got less load than was asked for. The whole campaign is also a single command: [`campaign/`](../campaign/README.md).

## See what it measures

**While it runs,** in the dashboards [Witness user and Scenario](../observability/README.md#grafana) of Grafana: k6 sends its numbers to Prometheus every 5 s. And in the cluster:

```sh
kubectl get pods -n k6                                          # the load and the witness
kubectl logs -n k6 job/witness-a-1 -c k6 --tail=5 --follow      # each page of the witness, as it asks for it
```

**At the end,** it says it in the terminal. This is how a pod-kill in D ended:

```text
witness: 0 of 124 purchases failed (0.0 %)
  pod ready: 5 s after (productcatalogservice-74f769595f-pbfcf)
  user served again: 0.0 s after
```

And it stays in `results/<run>/`, which isn't in git:

| File | What it holds |
|---|---|
| `run.json` | The scenario, the rates, how long it lasted and when |
| `<role>.log`, `<role>.state` | The log of each k6, and how it ended |
| `<role>-summary.json` | The exact numbers of the run, with the warm-up apart |
| `witness-requests.csv` | Each page of the witness: when, how long it took, what was answered |
| `scenario.json` | The commit that was measured |
| `fault.json`, `mttr.json` or `slowdown.json` | What the fault did, and what it cost |

## The two MTTR

The **MTTR** (*Mean Time to Repair*) is how long it takes to recover from a fault. There are two, from the moment when Chaos Mesh acted:

- **That of Kubernetes:** until the new pod is ready.
- **That of the user:** until the witness goes as before. First it looks at how it was going in the minute before: its worst stretch of 10 s (almost always, 100 % of good pages) is the baseline. It is taken as served at the first moment from which, for 30 s, each stretch of 10 s reaches that baseline. That way, a lone error doesn't make the wait longer, and a few good seconds in the middle of the fault don't make it shorter ([ADR 0005](../docs/adr/0005-metric-time-to-served-again.md)).

They aren't the same: with the resilience, the pod may take a little longer to be ready and the user notices nothing.

## The calibration

It raises the rate by 20 pages a second at a time, up to 300, 2 min in each step, against A, and stops at the first one that doesn't hold. **A step holds** if fewer than 1 % of the requests fail, if its p95 isn't over twice that of the first one (there is no queue yet) and if k6 sent everything that was asked for. The **saturation** is the last one that holds.

**The rate of the campaign is 60 % of the saturation** ([ADR 0006](../docs/adr/0006-calibration-of-the-rate.md)). It leaves room for the differences to come from the scenarios and not from the queue: at 60 % of use, a request waits on average 1.5 times what it takes to be served; at 90 %, 9 times.

In AKS, A saturated at 80 pages/s, so **the campaign goes at 48** ([ADR 0043](../docs/adr/0043-the-rate-and-the-limits-of-the-campaign.md)). In kind the number means nothing, because the five nodes share one computer.

## Decisions

- **Inside the mesh,** with its own proxy: if not, the mTLS `STRICT` of B and D would refuse its requests. It calls the Service of `frontend`, never the public entrance.
- **In the `carga` pool and with the same resources in the 4,** away from the shop.
- **k6 waits 10 s per page, and `frontend` cuts at 5,** so that the failure comes from the shop and not from k6.
- **Without retries:** a retry could go well and hide the fault that was provoked.
- **The virtual users are created before starting.** At 48 pages a second, if the shop gets stuck for 10 s, about 500 are needed at once; without a free one, the iteration is dropped. **A run with dropped iterations isn't valid** (fault 36).
- **The latency, as a histogram.** k6 gives a p95 for each page and for each response code, and averaging them doesn't give the real p95: the histograms are added up, and the p95 is worked out afterwards (fault 37).

The measurements behind it are in the [note](../docs/notes/load.md); the faults, in the [catalog](../docs/fault-catalog.md) (35 to 38).
