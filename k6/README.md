# Load of the campaign (k6)

The load and the user who watches (usuario testigo) of the experiment, with [k6](https://k6.io), run inside the cluster as Jobs in a namespace of their own, and the calibration of the rate of the campaign (Task 12). The model, the measurements and what they mean are in the [note](../docs/notas/load.md); the faults provoked, in the [fault catalog](../docs/fault-catalog.md) (35 to 38); the decisions on the second recovery time, the calibration, the cost of a gray failure and that of a noisy neighbor, in [ADR 0005](../docs/adr/0005-metric-time-to-served-again.md), [0006](../docs/adr/0006-calibration-of-the-rate.md), [0007](../docs/adr/0007-cost-of-a-gray-failure.md) and [0010](../docs/adr/0010-cost-of-a-noisy-neighbor.md). What is done to the scenario during a run is in [`chaos/`](../chaos/README.md), the faults, and [`isolation/`](../isolation/README.md), the intruder and the noisy neighbor.

| File | What it holds |
|---|---|
| [`load.js`](load.js) | The load: `RATE` page loads a second at a constant arrival rate, with the mix of `lib/mix.js` |
| [`witness.js`](witness.js) | The witness: `RATE` purchases a second (2), a new user each, who stops at the first page that fails; one line of JSON per page load |
| [`calibrate.js`](calibrate.js) | The calibration: the load in steps until the shop saturates, and the rate of the campaign, 60 % of the last step it held |
| [`lib/run.js`](lib/run.js) | What every script shares: labels, deadline, warm-up and measurement, virtual users, summary |
| [`lib/mix.js`](lib/mix.js) | The page mix of the load, from the pages and forms of [`e2e/lib/shop.js`](../e2e/lib/shop.js) |
| [`lab/fixed-vus.js`](lab/fixed-vus.js) | The load with fixed users instead of a fixed rate, only to see what the campaign avoids (fault 35) |
| [`job.yaml`](job.yaml) | One k6 process of one run, as a Job; `run.sh` fills it in |
| [`namespace.yaml`](namespace.yaml), [`netpol.yaml`](netpol.yaml), [`kustomization.yaml`](kustomization.yaml) | The namespace `k6`, in the mesh and under restricted Pod Security, what its pods may reach, and the scripts as ConfigMaps |
| [`run.sh`](run.sh) | One run against one scenario: the checks, the Jobs, the fault if there is one, the wait, the logs and the summaries, in `results/<run>/` |
| [`collect.py`](collect.py) | Splits the log of each pod into the summary of k6 and the witness's page loads |
| [`mttr.py`](mttr.py) | What a fault cost: the two recovery times of a pod-kill, until the new pod is ready and until the witness is served as before; or, for a gray failure, the purchases that failed while it was on and what it left behind |
| [`slowdown.py`](slowdown.py) | What a noisy neighbor cost: how many times slower the slowest pages of the witness were while it was on, against the 2 min before |

## The load and the witness

**The load** asks for `RATE` page loads a second whatever the shop's latency (`constant-arrival-rate`): an open model, in which users arrive whether the shop is fast or not, so that when it slows down the requests pile up as they would with real users. With a fixed number of users (`constant-vus`, a closed model), each one waits for its page before asking for the next: when the shop hangs they stop asking, and the latency of the moments the shop was worst goes unmeasured (coordinated omission, fault 35). Each page load is one iteration, picked by weight: home 20 %, product 45 %, cart 10 %, add to the cart 15 %, currency 5 %, order 5 %. Between them they reach the ten services. Each virtual user (VU) keeps its cookies: a returning user, with a session, a currency and a cart of their own, who only orders with something in the cart.

**The witness** is a user apart, in a pod of its own, so that the load generator can't slow it down: twice a second, a new user goes through the home page, a product, adding it to the cart and placing the order, and stops at the first page that fails. It writes one line of JSON per page load (when it was asked for, how long it took, the answer), from which `mttr.py` computes when the user was served again after a fault, to the millisecond.

Both run `WARMUP` (3 min) and then `DURATION` (5 min): two k6 scenarios, so that the summary of the measurement leaves the warm-up out. The warm-up isn't only for the shop to wake up: after ~10,000 calls, `currencyservice` stops for up to a second where it has a CPU limit, and that has to be over before anything is measured (fault 57, [ADR 0013](../docs/adr/0013-the-warm-up.md)). Every request waits up to 10 s, twice frontend's deadline: the cut is always the shop's (504), never k6's. No retries: k6 never retries a request, nor an arrival-rate executor an iteration.

**Virtual users.** Each VU runs one iteration at a time, so k6 needs rate × latency of them. When the shop hangs up to frontend's deadline of 5 s, many more: k6 creates them all before the run starts, since one created on demand comes too late and its iteration is dropped (fault 36). ~0.7 MiB each: the load has 1 GiB, enough up to ~180 page loads a second, with some room. A run in which k6 dropped iterations didn't send the rate asked, and `collect.py` flags it as not valid.

## Run

One run. All of those of the campaign, one after another, are one command too: [`campaign/`](../campaign/README.md).

From the root of the repo, in a session with the scenario up ([`argocd/README.md`](../argocd/README.md#a-session)):

```sh
k6/run.sh boutique-a a-1                                     # the load (20 a second) and the witness, 3m + 5m
FAULT=chaos/e2-pod-kill.yaml k6/run.sh boutique-a a-2        # the same with a pod-kill at minute 2 of the measurement
FAULT=isolation/e3-neighbor.yaml k6/run.sh boutique-a a-3    # with a noisy neighbor from minute 2 to 4
FAULT=isolation/e3-intruder.yaml k6/run.sh boutique-a a-4    # an intruder, with no load: ~80 s at most
RATE=50 WARMUP=30s DURATION=2m k6/run.sh boutique-c c-1      # another rate and length
k6/run.sh boutique-a cal-1 calibration                       # the calibration, steps of 2 min from 20 to 300
python3 k6/mttr.py results/a-2                               # what the fault cost, again
```

**Before anything else, three checks.** That no other run is going on: the Jobs of one that was killed go on by themselves, and their load would be measured with this one's (fault 53). That the scripts in the cluster are those of this checkout: Argo CD keeps the namespace, its NetworkPolicy and the scripts as git says ([`argocd/tools`](../argocd/tools/templates/k6.yaml)), and what is applied by hand is put back within 3 s, before k6 reads it or after (fault 47). To try a change of the scripts, it is pushed and Argo CD pointed at its branch ([`argocd/README.md`](../argocd/README.md#another-revision)); in a cluster without Argo CD, `kubectl apply -k k6`. And that the scenario is what git says, nothing has touched it since it was deployed and no pod runs in it that isn't of the shop ([`argocd/scenario.py`](../argocd/scenario.py)), which is checked again at the end: a run during which Argo CD synced anything, or after which the scenario isn't what it was, ends with code 1 (`NOT VALID`). A scenario that Argo CD has no application for, as the shop by hand, is measured as it is.

`run.sh` then creates one Job per role, waits for them, keeps the log of each pod and how it ended in `results/<run>/`, splits them with `collect.py`, and deletes the Jobs. It blocks until the run ends. Each run gets a name of its own (`<scenario>-<n>`): it is a label of every metric of k6, and the Jobs are named after it.

**With a fault** (`FAULT`, a file of [`chaos/`](../chaos/README.md) or [`isolation/`](../isolation/README.md)), it first checks that it can do its work, provokes it `FAULT_AT` into the measurement (2 min), follows it and deletes it, and says what it cost. The script of its directory does it, with the same two commands in both: `check` before the load and `run` during it. The fault needs the witness, whose start the moment counts from. If it wasn't the fault asked for, the run ends with code 1 and the reason (`NOT VALID`). Stopped halfway, it stops the load and ends the fault. One fault per run: a second one within a minute would spoil the baseline of the first.

**The intruder goes without a load,** unless the roles are given (`k6/run.sh boutique-a a-5 load witness`): whether it gets in doesn't depend on it.

What a run leaves in `results/<run>/`:

| File | What it holds |
|---|---|
| `run.json` | The scenario, the rates, the warm-up and the duration, and when the run started and ended (UTC) |
| `<role>.log`, `<role>.state` | The log of the pod, and how its k6 container ended |
| `<role>-summary.json` | The summary of k6: every metric of the run, exact, the measurement apart from the warm-up |
| `witness-requests.csv` | One row per page load of the witness: when, how long, the answer |
| `scenario.json` | With Argo CD: the commit that was measured, when it was deployed, and what was wrong with it, if anything |
| `fault.json`, `fault-object.json`, `mttr.json` | With a fault of Chaos Mesh: what it did and when, according to it, and what it cost ([`chaos/README.md`](../chaos/README.md#in-a-run)) |
| `fault.json`, `slowdown.json` | With the neighbor: where it was, the CPU it used and when, and what it cost. With the intruder, `fault.json` alone: each attempt and who stopped it ([`isolation/README.md`](../isolation/README.md)) |

`results/` is not in git: those of the campaign are kept as artifacts of the pipeline of the experiment.

## In Prometheus

Each k6 process pushes its metrics to Prometheus every 5 s (remote write), each sample with the time k6 took it, labeled with the scenario under test (`namespace`), the run and the role (load, witness, calibration). The latency goes as a native histogram, whose buckets Prometheus adds before computing a percentile, over any window: not as the percentiles k6 computes itself, one per answer code and since the start of the run, which can't be added or averaged into anything true (fault 37). When a run ends, k6 marks its series as ended. The recording rules of `boutique.k6` and `boutique.witness` ([`observability/rules.yaml`](../observability/rules.yaml)) and the dashboard of the witness read them ([`observability/README.md`](../observability/README.md)).

The rules of k6 are evaluated 15 s in the past, when everything it sends has arrived (fault 34).

The exact numbers of a run, the measurement alone, are in its summary; Prometheus has the series over time, warm-up included, with buckets ~9 % apart.

## The calibration

`calibrate.js` raises the rate in steps (`RATES`, 20 to 300 by 20; `STEP`, 2 min each, the first 30 s left out), against scenario A, and stops at the first step that doesn't hold: 1 % of the requests failed, the p95 is over twice that of the first step, or k6 dropped iterations with the shop answering (then the calibration measured k6: not valid). The rate of the campaign is 60 % of the last step held ([ADR 0006](../docs/adr/0006-calibration-of-the-rate.md)). `STOP=false` runs every step: the load in steps of E1 ([ADR 0012](../docs/adr/0012-what-e1-compares.md)). Either has the warm-up of any other run, at the rate of the first step in a calibration and of the last one in E1.

In kind the number means nothing: the five nodes share one machine, and the shop saturates when the machine does. The method is what is tried here, to run as it is in AKS.

## Security

The namespace `k6` has the labels of the mesh and of restricted Pod Security. Each pod runs as a user that isn't root, with no capability, no token of the API and a read-only filesystem, on the `carga` pool, with a CPU limit of 1 for the load and 250m for the witness, and 250m and 100m reserved: more than it ever used, and what it is sure to have where it shares its machine, in AKS ([ADR 0017](../docs/adr/0017-three-machines-in-aks.md)). Its NetworkPolicy lets it reach the DNS, `istiod` (for its proxy), the frontend of the shop by hand and of each scenario on 8082, and Prometheus on 9090 (remote write); in, only Prometheus, to read its proxy on 15090 (fault 33). In B and D, mTLS `STRICT` and the `AuthorizationPolicy` let any identity of the mesh reach `frontend`, k6's included.

## Lab tools apart

[`kind/watch`](../kind/README.md#watch-the-shop) and [`kind/load`](../kind/README.md#load-the-shop) stay for the hand experiments: a pod each in the namespace of the shop, which runs until deleted, the watch printing a line each time the answer changes. The faults 1 to 34 were measured with them. The campaign uses this directory.
