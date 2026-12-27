# The campaign

Every experiment, on every scenario, several times, with one command. One run is [`k6/run.sh`](../k6/README.md); here is what goes around it: which runs there are and in which order, whether each one counts, and what they say together. What the pilot in kind measured is in the [note](../docs/notas/pilot.md); how a long batch goes wrong without a word, in the [catalog](../docs/fault-catalog.md) (53 to 58).

| File | What it is |
|---|---|
| [`pilot.toml`](pilot.toml) | A plan: which experiments, on which scenarios, how many rounds, at which rate |
| [`campaign.py`](campaign.py) | Goes through a plan: deploys each scenario, runs the experiment, deletes the scenario, and repeats what doesn't count |
| [`results.py`](results.py) | Says whether each run counts and what its numbers are, and writes the index |
| [`tables.py`](tables.py) | A table for each hypothesis. The tests are in [`analysis/`](../analysis/README.md) |
| [`pipeline.py`](pipeline.py), [`Dockerfile`](Dockerfile) | The campaign from GitHub, and its image |
| [`rehearse.sh`](rehearse.sh) | The rehearsal of the pipeline, with kind inside a machine of GitHub |
| [`lab/`](lab) | Two short plans: `short.toml`, for after a change that could move a measure, and `github.toml`, for the rehearsal |

## Run it

With Argo CD at the commit of this checkout ([`argocd/README.md`](../argocd/README.md#another-revision)):

```sh
python3 campaign/campaign.py plan campaign/pilot.toml       # the order and how long it takes; runs nothing
python3 campaign/campaign.py run campaign/pilot.toml        # all of it, or what is missing
python3 campaign/campaign.py index campaign/pilot.toml      # a row for each run, and what is missing
python3 campaign/tables.py campaign/pilot.toml              # what it says about each hypothesis
```

**It can be stopped at any moment.** The same command goes on with what is missing: what is done is what there is in `results/<plan>/`.

**While it runs,** don't push to the branch that Argo CD reads, nor change this checkout: a campaign is measured at one commit. To go on at another one, `--why 'the reason'`.

**A part of it:** `--session 1`, `--round 2`, or `--run r1-e2-a`.

**In kind,** leave the computer plugged in and alone. It waits if the desktop is busy, and a run with a busy machine doesn't count.

## The plan

The only place that says what is run. A round is every experiment once on each of its scenarios; `sessions = [2]` is one session of two rounds, and the campaign in AKS will be `[3, 2]`. The order comes from `seed`, and every second round goes backwards ([ADR 0011](../docs/adr/0011-order-and-repetition-of-the-runs.md)). `[reference]` is scenario A without a fault, again and again, to see what the hours do.

For AKS, another plan: its own `name`, the rate of its calibration ([ADR 0006](../docs/adr/0006-calibration-of-the-rate.md)), the steps of E1 at half, once and one and a half that rate ([ADR 0012](../docs/adr/0012-what-e1-compares.md)), a warm-up of 3 min ([ADR 0013](../docs/adr/0013-the-warm-up.md)) and no `[machine]`, which is only for kind.

## What it leaves

In `results/<plan>/`, a directory for each attempt, also those that don't count, and:

- **`index.csv`:** a row for each attempt: `valid`, `not valid` with the reason, `cut` or `missing`. A run is repeated only for a reason of ADR 0011, never because of its number, and three times at most.
- **`measures.csv`:** every number of the runs that count, which is what the analysis reads. `inf` is a number worse than any that could be measured; empty, one that is missing.
- **`tables.md`:** the tables.

## The pipeline

The campaign in AKS is launched from GitHub, a session at a time ([ADR 0033](../docs/adr/0033-the-pipeline-of-the-experiment.md), [the note](../docs/notas/experiment.md)). The cluster and Argo CD come before, from [`infra.yaml`](../.github/workflows/infra.yaml).

```sh
gh workflow run experiment.yaml -R pgr866/microservices-demo --ref main -f cluster=aks -f plan=campaign/<plan>.toml -f session=1 -f revision=<tag>
gh workflow run experiment.yaml -R pgr866/microservices-demo --ref <branch>      # the rehearsal, in kind: ~1 h
```

- **`plan`** checks that the revision is in the history of `main`, and says which rounds there are.
- **`round`,** a job for each round: the author approves each one. A round is ~3 h 20 min, and GitHub cuts a job at 6 h.
- **`analysis`,** at the end, puts the report in the page of the run.

What was measured is kept each minute in the storage of the state of Terraform, in `tfstate/campaign/<plan>/`. If a job is cut, the same command goes on from there. To have it here:

```sh
az storage blob download-batch --account-name <the storage of the state> --source tfstate --pattern 'campaign/<plan>/*' --destination results/kept --auth-mode login
mkdir -p results/<plan> && cp results/kept/campaign/<plan>/campaign.json results/<plan>/
for run in results/kept/campaign/<plan>/*.tar.gz; do tar -xzf "$run" -C results/<plan>; done
```
