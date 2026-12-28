# 0036. The campaign in two scripts, and its pipeline with what Microsoft and GitHub already have

- Status: Accepted. Replaces [0033](0033-the-pipeline-of-the-experiment.md); changes when a run doesn't count of [0011](0011-order-and-repetition-of-the-runs.md), and, only for the job of the campaign, the rule of [0020](0020-the-job-that-gets-into-azure.md) that no code of others sits next to the pass
- Date: 2026-12-27

## Context

`campaign/` is what runs the experiment, the centre of the thesis, and had grown to ten files and ~1,900 lines. A third of that was to launch it from GitHub: a script of its own to get into Azure, to keep the results and to pass them from one job to the next, its image, its rehearsal, and 340 lines more in the CI to try all of that against what isn't there. Around the runs there were checks of things that had never happened. The author has to defend it, and asked for what isn't needed to go (decided by the author).

What the 125 attempts recorded until now say: 5 didn't count. Two were cut by hand, in two something changed in the cluster, and in one the computer went to sleep. Nothing else ever made a run not count.

## Decision

**Two scripts.** [`campaign.py`](../../campaign/campaign.py) goes through the plan; [`results.py`](../../campaign/results.py) says whether each run counts and what its numbers are. The tables by hypothesis go: the report of [`analysis/`](../../analysis/README.md) has the median and the range of each scenario, and `measures.csv`, each round.

**A run doesn't count** if:

1. k6/run.sh said so: the scenario wasn't what git says, before or after, something was synced meanwhile, or the fault wasn't the one asked for.
2. k6 didn't get to its end, or didn't send all that it was asked to.
3. Prometheus has nothing of its CPU.
4. It was cut before its end.

Gone: files that are of another run, two runs at once (`k6/run.sh` already refuses to start next to another), holes in Prometheus, and, in kind, a busy desktop and little memory, which whoever measures looks at before ([`kind/README.md`](../../kind/README.md#before-measuring)). The rest of ADR 0011, the order, the three attempts and that a number is never a reason, stays.

**One commit, with no exceptions.** To measure at another one, another plan or another folder.

**The pipeline is one job of [`experiment.yaml`](../../.github/workflows/experiment.yaml),** once for each round, one after another, each approved by the author, as before. Each step is an action or a few commands: `azure/login`, `az aks get-credentials`, the same `campaign.py run --round N` that works on the computer of the author, `az storage` and `analysis/run.sh`.

- **`azure/login` sits next to the pass,** the first code of others that does. It is Microsoft's, fixed by its SHA, and only here: the jobs that create and destroy still have none.
- **What was measured is still kept in the storage of the state,** private, now in `tfstate/results/<plan>/` and when the round ends, also if it was cut. Not as an artifact of GitHub: in a public repository anybody with an account can download it.
- **The revision has to be in the history of `main`,** which `git` says before the job gets into Azure.

## Consequences

- `campaign/` is five files and ~800 lines, and what launches it from GitHub goes from ~1,200 lines, with what tried it, to ~110.
- **If the machine of GitHub dies,** what that round had measured is lost, up to 3 h 20 min and less than 2 €. Before, it was a minute.
- **There is no rehearsal in GitHub.** The job is tried for the first time in the second session in Azure. If it fails there, the campaign is launched from the computer of the author, with the same command.
- **Nothing of what is measured changes:** with 13 recorded campaigns, the index and every number that stays are the same as before, and the report of the pilot, byte by byte.
- In kind, nobody notices a busy computer any more: a run measured with a video on would count.
