# The campaign

*[Español](README.es.md)*

Every experiment, on every scenario, several times, with one command. One run is [`k6/run.sh`](../k6/README.md); here is what goes around it: which runs there are and in which order, and whether each one counts. What the pilot in kind measured is in the [note](../docs/notas/pilot.md).

| File | What it is |
|---|---|
| [`campaign.toml`](campaign.toml) | The plan of the campaign: which experiments, on which scenarios, how many rounds, at which rate |
| [`pilot.toml`](pilot.toml) | That of the pilot, in kind |
| [`campaign.py`](campaign.py) | Goes through a plan. For each run: deploys the scenario, runs the experiment, deletes the scenario, and repeats the run if it doesn't count |
| [`results.py`](results.py) | Says whether each run counts and what its numbers are |
| [`lab/short.toml`](lab/short.toml), [`lab/aks.toml`](lab/aks.toml) | Two short plans, for after a change that could move a measure: in kind (~23 min) and in AKS (~55 min) |

## Run it

With Argo CD at the commit of this checkout ([`argocd/README.md`](../argocd/README.md#another-revision)):

```sh
python3 campaign/campaign.py plan campaign/pilot.toml       # the order and how long it takes; runs nothing
python3 campaign/campaign.py run campaign/pilot.toml        # all of it, or what is missing
python3 campaign/campaign.py index campaign/pilot.toml      # a row for each run, and what is missing
analysis/run.sh results/pilot/measures.csv                  # what it says about each hypothesis
```

**It can be stopped at any moment.** The same command goes on with what is missing: what is done is what there is in `results/<plan>/`.

**A campaign is one commit.** While it runs, don't push to the branch that Argo CD reads, nor change this checkout.

**A part of it:** `--session 1`, `--round 2`, or `--run r1-e2-a`.

**In kind,** leave the computer plugged in and alone, and look at it before ([`kind/README.md`](../kind/README.md#before-measuring)): nothing notices that it was busy.

## The plan

The only place that says what is run. A round is every experiment once on each of its scenarios; `sessions = [3, 2]` is three rounds in the first session and two in the second. The order comes from `seed`, and every second round goes backwards ([ADR 0011](../docs/adr/0011-order-and-repetition-of-the-runs.md)). `[reference]` is scenario A without a fault, again and again, to see what the hours do.

That of the campaign has the rate of the calibration in AKS ([ADR 0006](../docs/adr/0006-calibration-of-the-rate.md) and [0043](../docs/adr/0043-the-rate-and-the-limits-of-the-campaign.md)), the steps of E1 at half, once and one and a half that rate ([ADR 0012](../docs/adr/0012-what-e1-compares.md)), and a warm-up of 3 min ([ADR 0013](../docs/adr/0013-the-warm-up.md)).

## What it leaves

In `results/<plan>/`, a directory for each attempt, also those that don't count, and:

- **`index.csv`:** a row for each attempt: `valid`, `not valid` with the reason, `cut` or `missing`. A run is repeated only for a reason of [ADR 0036](../docs/adr/0036-the-campaign-in-two-scripts.md), never because of its number, and three times at most.
- **`measures.csv`:** every number of the runs that count, which is what the analysis reads. `inf` is a number worse than any that could be measured; empty, one that is missing.

## From GitHub

The campaign in AKS is launched from GitHub, a job for each round ([the note](../docs/notas/experiment.md)). The cluster and Argo CD come before, from [`infra.yaml`](../.github/workflows/infra.yaml).

```sh
gh workflow run experiment.yaml -R pgr866/microservices-demo --ref main -f plan=campaign/<plan>.toml -f rounds='[1, 2, 3]' -f revision=<tag>
```

The author approves each round when it begins; the second session is `[4, 5]`. What was measured is kept in the storage of the state of Terraform, and each round shows its report in the page of the run. To have it here:

```sh
az storage blob download-batch --account-name <the storage of the state> --auth-mode login --source tfstate --pattern 'results/<plan>/*' --destination .
```
