# The campaign

*[Español](README.es.md)*

Every experiment, on every scenario, several times, with a single command. One run is [`k6/run.sh`](../k6/README.md); here is what goes around it: which runs there are and in which order, and whether each one is valid.

| File | What it is |
|---|---|
| [`campaign.toml`](campaign.toml) | The plan of the campaign: which experiments, on which scenarios, how many rounds, at which rate |
| [`pilot.toml`](pilot.toml) | That of the pilot, in kind |
| [`campaign.py`](campaign.py) | Goes through a plan. For each run: deploys the scenario, does the experiment, deletes the scenario and repeats the run if it isn't valid |
| [`results.py`](results.py) | Says whether each run is valid and what its numbers are |
| [`lab/short.toml`](lab/short.toml), [`lab/aks.toml`](lab/aks.toml) | Two short plans, for after a change that could move a measure: in kind (~23 min) and in AKS (~55 min) |

## How it works

- **Pilot:** the campaign on a small scale, in kind, to find errors in the method. **Campaign:** the real measurement, in AKS.
- **Plan:** the list of everything that will be measured. It is written before starting, so that it isn't changed depending on the results, and it is the only place that says it.
- **Run:** measuring once an experiment on a scenario, ~10 min. 3 of warm-up, which don't count ([ADR 0013](../docs/adr/0013-the-warm-up.md)), and 5 of measurement, with the fault at minute 2.
- **Round:** each experiment once on each of its scenarios. ~3 h 35 min in AKS.
- **Session:** a day with the cluster on. `sessions = [3, 2]` is three rounds in the first one and two in the second.

In each run, `campaign.py` deploys the scenario from scratch (with Redis empty), measures, deletes it, takes the numbers out of Prometheus to CSV and decides whether it is valid. **Only the scenario being measured exists.**

| Experiment | What it does | Hypothesis | Scenarios |
|---|---|---|---|
| `e1` | Three steps of 2 min, at half, once and one and a half times the rate, without faults. The one in the middle is compared ([ADR 0012](../docs/adr/0012-what-e1-compares.md)) | H1 | A0, A, B, C, D |
| `e2` | Kills a pod of the catalog | H4a, H4b | A, B, C, D |
| `e2b` | A gray failure of 90 s | H4c | A, B, C, D, C′ |
| `e3i` | The intruder | H2 | A, B, C, D |
| `e3n` | The noisy neighbor | H3 | A, B, C, D |
| `ref` | A without any fault, when the session opens and when each round closes: whether the cluster is still the same | | A |

## Run it

With Argo CD at the commit of this copy of the repository ([how](../argocd/README.md#another-revision)):

```sh
python3 campaign/campaign.py plan campaign/pilot.toml       # the order and how long it takes; runs nothing
python3 campaign/campaign.py run campaign/pilot.toml        # all of it, or what is missing
python3 campaign/campaign.py index campaign/pilot.toml      # a row for each run, and what is missing
analysis/run.sh results/pilot/measures.csv                  # what it says about each hypothesis
```

- **To try it,** the short plan, of 6 runs and ~23 min: `campaign/lab/short.toml`.
- **A part of it:** `--session 1`, `--round 2` or `--run r1-e2-a`.
- **It can be stopped at any moment.** The same command goes on with what is missing: what is done is what there is in `results/<plan>/`.
- **While it runs,** don't push to the branch that Argo CD reads, nor change this copy of the repository.
- **In kind,** leave the computer plugged in and alone, and [look at it before](../kind/README.md#before-measuring): nothing notices that it was busy.

### What it leaves

In `results/<plan>/`, a folder for each attempt, also those that aren't valid, and:

- **`index.csv`:** a row for each attempt: `valid`, `not valid`, with the reason, `cut` or `missing`.
- **`measures.csv`:** every number of the runs that are valid, which is what [the analysis](../analysis/README.md) reads. `inf` is a number worse than any that could be measured; empty, one that is missing.

## Rules fixed before measuring

- **5 rounds, 3 on one day and 2 on another.** If two scenarios were the same, the probability that the 5 values of one all fell on one side of the 5 of the other would be 0.8 %. With 3 rounds it would be 10 %, and no test could come out.
- **The order:** within each experiment, the scenarios go one after another, so that what is compared is close in time. The seed of the plan draws it, and every second round goes backwards, so that the passing of the hours affects them all the same ([ADR 0011](../docs/adr/0011-order-and-repetition-of-the-runs.md)).
- **A run is only repeated if it isn't valid, never because of its number,** and three attempts at most. It isn't valid if it didn't finish, if the fault wasn't the one asked for, if k6 dropped iterations, if the scenario wasn't that of git or if data are missing ([ADR 0036](../docs/adr/0036-the-campaign-in-two-scripts.md)).
- **4 attempts in a row that aren't valid stop the campaign:** what is broken is the cluster, not the run.
- **A single commit,** fixed with a `git tag`: the whole campaign is measured with the same code.
- **The images, downloaded before starting** on each node: the MTTR measures how long the pod takes to start, not to download its image.
- **Without production:** `campaign.py` refuses to measure with it.

The rate, 48 pages a second, comes from [the calibration in AKS](../k6/README.md#the-calibration). The plan is 117 runs, 17 h.

## From GitHub

The campaign in AKS is launched by [`experiment.yaml`](../.github/workflows/experiment.yaml), by hand. The cluster and Argo CD come before, from [`infra.yaml`](../terraform/README.md#a-session).

```sh
gh workflow run experiment.yaml -R pgr866/microservices-demo --ref main -f plan=campaign/<plan>.toml -f rounds='[1, 2, 3]' -f revision=<tag>
gh run watch -R pgr866/microservices-demo                    # how it is going; or in the page of Actions, where it is approved
```

- **A job per round, one after another,** which the author approves when it begins: a job of GitHub lasts 6 h at most, and a session, about 10. The second session is `[4, 5]`.
- **Each job** downloads the code of the tag, checks that it comes from `main`, gets into Azure and into the cluster, brings down what was already measured, does its round, keeps what was measured and shows the report in the page of the run.
- **What was measured is kept in the storage of the state of Terraform,** also if the round is cut. It outlives the cluster: session 2 goes on from session 1. They don't go as artifacts of GitHub because, in a public repository, anyone can download them.
- **If something is missing, the job ends in red,** and it is seen before approving the next one.

To have it here:

```sh
az storage blob download-batch --account-name <the storage of the state> --auth-mode login --source tfstate --pattern 'results/<plan>/*' --destination .
```

The name of the storage is in `terraform/state.tfbackend`, which `bootstrap.sh` writes.

## What the pilot gave

47 runs in 5 h 27 min, in kind, all valid. **It says that the mechanisms of measuring work, not how much will come out:** the five nodes share the CPU of the computer.

| Hypothesis | Number | Result in kind |
|---|---|---|
| **H1** | p95 of B / A and D / C (margin of ±10 %) | 1.00, with 3 min of warm-up |
| **H2** | Attempts in which the intruder reads the carts | 40 of 40 in A and C; 0 of 40 in B and D |
| **H3** | How many times slower the witness goes with the neighbor | A 5.6-8.5; C 3.9-5.6; B and D, ~1 |
| **H4a** | The new pod, ready; the witness, served; purchases lost | A and B: 3 s; 3.3-4.1 s; 6-8. C and D: 4-5 s; it notices nothing; 0 |
| **H4b** | What Kyverno takes with the new pod | 0 in A and C; ~5 ms in B and D |
| **H4c** | Purchases that fail during the gray failure | 100 % in A and B; 81-88 % in C′; 8-12 % in C; 13-16 % in D |

The whole story, in the [note of the pilot](../docs/notes/pilot.md) and in [that of the pipeline](../docs/notes/experiment.md).
