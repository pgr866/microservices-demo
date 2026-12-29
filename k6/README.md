# Load of the campaign (k6)

*[Español](README.es.md)*

[k6](https://k6.io) plays the users of the shop, from inside the cluster, in a namespace of its own. The measurements and why it is like this are in the [note](../docs/notas/load.md); the faults, in the [catalog](../docs/fault-catalog.md) (35 to 38).

| File | What it is |
|---|---|
| [`load.js`](load.js), [`lib/mix.js`](lib/mix.js) | **The load:** `RATE` page loads a second (20), however long the shop takes to answer, and how often each page is asked for |
| [`witness.js`](witness.js) | **The witness:** twice a second a new user buys a product, and stops at the first page that fails |
| [`calibrate.js`](calibrate.js) | The load in steps: the calibration of the rate, E1 and the demo of the autoscaler |
| [`lib/run.js`](lib/run.js) | What the three share |
| [`run.sh`](run.sh), [`job.yaml`](job.yaml) | One run, and the Job that it creates for each k6 |
| [`collect.py`](collect.py) | Splits the log of each k6 into its summary and the pages of the witness |
| [`mttr.py`](mttr.py) | What a fault cost: the two recovery times, or the purchases that failed (H4) |
| [`slowdown.py`](slowdown.py) | What the noisy neighbor cost: how many times slower the pages were (H3) |
| [`namespace.yaml`](namespace.yaml), [`netpol.yaml`](netpol.yaml), [`kustomization.yaml`](kustomization.yaml) | What Argo CD keeps in the cluster: the namespace, whom k6 may talk to, and the scripts |

## Run

With the scenario up ([`argocd/README.md`](../argocd/README.md#a-scenario)), from the root of the repo:

```sh
k6/run.sh boutique-a a-1                                     # the load and the witness
FAULT=chaos/e2-pod-kill.yaml k6/run.sh boutique-a a-2        # with a pod-kill at minute 2 of the measurement
FAULT=isolation/e3-neighbor.yaml k6/run.sh boutique-a a-3    # with a noisy neighbor from minute 2 to 4
FAULT=isolation/e3-intruder.yaml k6/run.sh boutique-a a-4    # an intruder, with no load: ~80 s at most
RATE=50 WARMUP=30s DURATION=2m k6/run.sh boutique-c c-1      # another rate and length
k6/run.sh boutique-a cal-1 calibration                       # the calibration
```

A run is 3 min of warm-up, which don't count, and 5 of measurement. `run.sh`:

1. **Checks** that no other run is going on, that the scripts in the cluster are those of this checkout, that the scenario is what git says and that the fault can do its work.
2. **Creates the load and the witness,** each in a pod of its own, so that the load can't slow the witness down.
3. **Provokes the fault** at its moment ([`chaos/`](../chaos/README.md) or [`isolation/`](../isolation/README.md)).
4. **Keeps the logs, says what the fault cost,** and checks again that the scenario is what git says.

It ends with code 1 and the reason (`NOT VALID`) if the fault wasn't the one asked for or something changed the scenario. If k6 dropped iterations it says so too: the shop got less load than asked. The whole campaign is one command too: [`campaign/`](../campaign/README.md).

What it leaves in `results/<run>/`, which isn't in git:

| File | What it holds |
|---|---|
| `run.json` | The scenario, the rates, how long it lasted and when |
| `<role>.log`, `<role>.state` | The log of each k6, and how it ended |
| `<role>-summary.json` | The exact numbers of the run, the warm-up apart |
| `witness-requests.csv` | Each page of the witness: when, how long, the answer |
| `scenario.json` | The commit that was measured |
| `fault.json`, `mttr.json` or `slowdown.json` | What the fault did, and what it cost |

While it runs, k6 sends its metrics to Prometheus every 5 s, for the dashboards and the CSV of [`observability/`](../observability/README.md).

## The calibration

It raises the rate from 20 to 300 page loads a second, 2 min each step, against scenario A, and ends at the first step that fails: 1 % of failures, a p95 over twice that of the first step, or iterations that k6 didn't send. The rate of the campaign is 60 % of the last step that held ([ADR 0006](../docs/adr/0006-calibration-of-the-rate.md)). In kind the number means nothing, because the five nodes share one machine: it is measured in AKS.
