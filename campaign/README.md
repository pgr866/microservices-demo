# The campaign

Every experiment, on every scenario, several times, one after another, with one command (Task 12). Here there is only what goes around a run: what is run and in which order, whether each run counts, whether there is one missing, and what all of them say together. A run itself is [`k6/run.sh`](../k6/README.md), with its fault from [`chaos/`](../chaos/README.md) or [`isolation/`](../isolation/README.md), on a scenario that Argo CD deploys ([`argocd/`](../argocd/README.md)). What the pilot in kind measured, and what it means, is in the [note](../docs/notas/pilot.md); how a long batch goes wrong without a word, in the [fault catalog](../docs/fault-catalog.md) (53 to 58); the order and when a run is repeated, in [ADR 0011](../docs/adr/0011-order-and-repetition-of-the-runs.md); what E1 compares, in [ADR 0012](../docs/adr/0012-what-e1-compares.md); the warm-up, in [ADR 0013](../docs/adr/0013-the-warm-up.md).

| File | What it holds |
|---|---|
| [`pilot.toml`](pilot.toml) | The plan of the pilot: which experiments, on which scenarios, how many rounds, at which rate |
| [`campaign.py`](campaign.py) | Goes through a plan: deploys each scenario from scratch, runs the experiment, takes it down, exports it, and repeats what doesn't count |
| [`results.py`](results.py) | Says whether each run counts and what its numbers are, from its files, and writes the index |
| [`tables.py`](tables.py) | A table for each hypothesis, how much each number varies, and the same numbers from the CSV and from Prometheus |
| [`pipeline.py`](pipeline.py) | The jobs of the pipeline of the experiment, in GitHub: which commit and which rounds, and then a round in each job, with what was measured kept from one job to the next ([below](#the-pipeline)) |
| [`Dockerfile`](Dockerfile) | Its image: Python, kubectl, git and the GNU tools that the scripts were written with; and, for the rehearsal, kind, Helm and the command of Cilium |
| [`rehearse.sh`](rehearse.sh) | The rehearsal of the pipeline, with kind inside a machine of GitHub |
| [`lab/`](lab) | Short plans: to see `campaign.py` fail (`short.toml`), to rehearse the pipeline in GitHub (`github.toml`), and those behind the decisions on E1 and the warm-up |

## Running it

With a session open at the commit of this checkout ([`argocd/README.md`](../argocd/README.md)), and nothing in it changed:

```sh
python3 campaign/campaign.py plan campaign/pilot.toml       # the order and how long it takes; runs nothing
python3 campaign/campaign.py run campaign/pilot.toml        # all of it, or what is missing
python3 campaign/campaign.py index campaign/pilot.toml      # a row for each run, and what is missing
python3 campaign/tables.py campaign/pilot.toml              # what it says about each hypothesis
```

```text
22:25:14  every image is on every node that needs it
22:25:14  1 of 47: ref-1-0, attempt 1, 6 min
boutique-a: up in 40 s, at 0fb784db (feat/pilot)
boutique-a: down in 13 s
22:33:01  pilot-ref-1-0-1: valid, 37.34 ms, slowest pages
```

**It can be stopped at any moment,** with Ctrl+C, by a pipeline or by a power cut. The same command goes on with the run that was missing. Nothing is written down apart from the results of each run: what is done is what there is in `results/<plan>/`, against what the plan says there has to be.

**In kind, leave the machine alone:** plugged in, with the lid open and nothing heavy on it. It looks by itself before each run, waits if the desktop is busy, and starts the API server of kind again if it has left too little memory. A run during which the machine was busy doesn't count.

**It can be started right after a push:** it waits until everything that Argo CD reads from git is at that commit. If not, Argo CD would sync it in the middle of the first run, which then wouldn't count.

**The images of the registry.** It looks in each machine for those that Argo CD deploys there: the overlay with the component that is added to it ([`argocd/README.md`](../argocd/README.md#the-images-of-the-registry)), which has to be in this checkout, that is, in the branch or the tag of the session; that of the registry of GitHub in kind, that of ACR in AKS. The nodes download them the first time.

**While it runs, don't push** to the branch that Argo CD reads, nor change a file of this checkout. It would stop before the next run: a campaign is measured at one commit. To go on at another one on purpose, `--why 'the reason'`, which stays with the results.

**A part of it:** `--session 1` runs one day of the plan, `--round 2` one round with the reference runs that open and close it, `--round next` the first round that has something left to do, and `--run r1-e2-a`, one run (several, if repeated). `--for 5h15m` begins no attempt that couldn't end within that time. Each is a command of its own, with nothing to pass to the next but `results/`. It exits with 0 if every run it was asked for is there and valid, 1 if one is missing, 2 if it couldn't go on or broke, 3 if its time was up first, and 130 if it was stopped.

## The pipeline

The campaign in AKS is launched from GitHub, a session at a time, with [`experiment.yaml`](../.github/workflows/experiment.yaml) ([ADR 0033](../docs/adr/0033-the-pipeline-of-the-experiment.md), [the note](../docs/notas/experiment.md)). The cluster and Argo CD at the tag come before, from [`infra.yaml`](../.github/workflows/infra.yaml) (`-f revision=<tag>`), with the net of the computer armed ([`terraform/README.md`](../terraform/README.md)).

```sh
gh workflow run experiment.yaml -R pgr866/microservices-demo --ref main -f cluster=aks -f plan=campaign/<plan>.toml -f session=1 -f revision=<tag>
```

- **`plan`,** with no pass and the code of `main`: the revision is in the history of `main`, and the plan, at that commit, has that session and no `[machine]`. It says which commit the next jobs check out, and how many rounds there are.
- **`round`,** one job for each round, one after another: **the author approves each one** when it begins, in the page of the run. Each takes the first round of the session with something left to do (`campaign.py run --round next --for 5h15m`): a round is ~3 h 20 min, and GitHub cuts a job at 6 h. It gets into the cluster with the pass of the identity of GitHub and gives the campaign only a kubeconfig with that cluster; before, it restores what was measured; meanwhile, each minute, it keeps what changed.
- **`analysis`,** with no pass, at the end: [`analysis/`](../analysis/README.md) on the `measures.csv` of the last round, its report in the page of the run, and an artifact with it, the index and the tables.

**Where what was measured is kept:** in the storage of the state of Terraform, in `tfstate/campaign/<plan>/`, each attempt a `tar.gz` of its directory, and `campaign.json`. It outlives the cluster, and the second session goes on from the first. To have it here:

```sh
az storage blob download-batch --account-name <the storage of the state> --source tfstate --pattern 'campaign/<plan>/*' --destination results/kept --auth-mode login
mkdir -p results/<plan> && cp results/kept/campaign/<plan>/campaign.json results/<plan>/
for run in results/kept/campaign/<plan>/*.tar.gz; do tar -xzf "$run" -C results/<plan>; done
python3 campaign/campaign.py index campaign/<plan>.toml                # what there is, and what is missing
```

**If a job is cut,** or GitHub falls: what it measured until its last minute is kept, and the run that was going on counts as cut. The same command goes on with what is left. **If a round says no,** the next ones don't run: what it says comes first.

**Its rehearsal,** with kind inside a machine of GitHub (4 CPUs, 16 GB), from any branch that has the workflow once GitHub knows it (a push to a lab branch with `on: push`, the first time):

```sh
gh workflow run experiment.yaml -R pgr866/microservices-demo --ref <branch>      # cluster kind, campaign/lab/github.toml: ~1 h
```

It brings up kind, the tools and a session at that commit, and runs [`lab/github.toml`](lab/github.toml) round by round as the jobs of AKS would, each from an empty folder with what was kept restored, and one of them with 12 min, which has to stop halfway. Its numbers aren't worth anything.

## The plan

A [TOML file](pilot.toml), and the only place that says what is run. `sessions = [2]` is one session of two rounds; the campaign in AKS is `[3, 2]`, two days. A round is every experiment once on each of its scenarios. The order is drawn from `seed`, with each experiment in a block and every second round backwards ([ADR 0011](../docs/adr/0011-order-and-repetition-of-the-runs.md)). `[reference]` is scenario A with no fault, at the beginning of a session and at the end of each round: the same thing measured again and again, to see what the hours do.

**For AKS,** a plan with another `name`, the rate of its own calibration ([ADR 0006](../docs/adr/0006-calibration-of-the-rate.md)), the steps of E1 at half, once and one and a half that rate, a warm-up of 3 min or of 5,000 page loads, whichever is longer ([ADR 0013](../docs/adr/0013-the-warm-up.md)), and without `[machine]`, which is only for nodes that share one machine with a desktop.

A plan can't be changed once it is begun: its results have the plan inside, and another one under the same name is refused.

## What there is of each run

`results/<plan>/<plan>-<run>-<attempt>/`, each attempt in its own directory, also those that don't count:

| File | What it holds |
|---|---|
| `attempt.json`, `done.json` | What was going to be run, at which commit, on which node each pod landed, and how it ended. Without the second, it was cut |
| `output.txt` | What `k6/run.sh` said |
| `*-summary.json`, `witness-requests.csv`, `fault.json`, `mttr.json`, `slowdown.json`, `scenario.json` | What `k6/run.sh` leaves ([`k6/README.md`](../k6/README.md)) |
| `machine.csv` | The CPU of the desktop, the memory left and the frequency of the CPU, every 5 s (kind only) |
| `prometheus/` | Every recording rule over the run, and the memory and CPU of the platform, in CSV |

**`index.csv`** has a row for each attempt, and one for each run that nobody made:

| Status | What it means |
|---|---|
| `valid` | It counts. If the script that reads its number failed, it says so, and the run still counts: what has to be put right is the script |
| `not valid` | It was repeated, and `why` says which of the reasons of [ADR 0011](../docs/adr/0011-order-and-repetition-of-the-runs.md) it was. None of them is its number |
| `cut` | It was stopped before its end. It is one of the three attempts |
| `missing` | It is in the plan and there is no valid run of it |
| `not in the plan` | A directory that nobody asked for |

**`measures.csv`** is what the analysis reads: a row for each number of each valid run, with its round, its session and the factors of its scenario (mesh, security, resilience). Both are written again from the files of the runs every time, never added to. A number worse than any that could be measured is `inf`: the user never served again before the run ended, or so many pages failed while the neighbor was on that there is no p95. Empty is only a number that the run didn't give ([ADR 0032](../docs/adr/0032-the-analysis-of-the-campaign.md)).

## The tables

`campaign/tables.py` prints, and writes to `results/<plan>/tables/`, a table for each hypothesis, the comparisons within each round, how much the same thing varies from one round to another, how many rounds H1 asks for, and what the hours did to scenario A. It isn't the analysis of the campaign, which has the tests and the intervals: that is [`analysis/`](../analysis/README.md), with the same reading and the same comparisons.

```sh
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090 &
python3 campaign/tables.py campaign/pilot.toml --prometheus http://127.0.0.1:9090
```

With `--prometheus` it works out the numbers of each run twice more, from the CSV and from the raw counters, and says how far apart they are. What is counted has to be the same to the last one. What is measured, like CPU or a percentile from buckets, has a margin. Prometheus keeps a week, and nothing once its pod is gone.

## Seeing it fail

[`lab/short.toml`](lab/short.toml) has four short runs, ~15 min. These are the things to try, each in the [fault catalog](../docs/fault-catalog.md) with what came out:

- Cut it with Ctrl+C in the middle of a run, and go on; then with `kill -9` (fault 53).
- Delete the directory of a run, or copy the files of one into another, and ask for the index (fault 54).
- Change the scenario by hand during a run: `kubectl scale deployment adservice -n boutique-c --replicas=3` (it doesn't count, and is repeated).
- Remove an image from a node, and start it (fault 56).
