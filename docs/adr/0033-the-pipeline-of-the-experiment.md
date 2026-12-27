# 0033. The pipeline of the experiment: a job for each round, approved, with what was measured kept in the storage of the state

- Status: Superseded by [0036](0036-the-campaign-in-two-scripts.md)
- Date: 2026-12-18

## Context

The campaign is five rounds in two sessions, of 10 and 7 hours ([ADR 0011](0011-order-and-repetition-of-the-runs.md), [the pilot](../notas/pilot.md)), and [`campaign/campaign.py`](../../campaign/campaign.py) runs them with one command, from a checkout at the commit that Argo CD reads, with `kubectl` on the cluster. Task 11 wants it launched from GitHub, so that a session doesn't depend on the computer of the author. What was in the way:

- **GitHub cuts a job at 6 hours.** A session doesn't fit in one.
- **What one job measured has to reach the next one,** and the session after. The way that GitHub offers, an artifact, is uploaded only by its own action: a step that runs a command doesn't get the credential that it needs (tried in a lab, 18 December 2026). And no code of others sits next to the pass of Azure ([ADR 0020](0020-the-job-that-gets-into-azure.md)): the same job can't have the pass, to get into the cluster, and upload an artifact.
- **The environment `azure` admits only `main`,** and the campaign is measured at a tag ([ADR 0029](0029-the-cd-with-the-cluster.md)). A job of `main` that checks out a tag runs the code of the tag next to the pass, and a tag can be put on any commit.
- **A workflow that is only started by hand exists for GitHub only once it is in `main`,** says its documentation. Tried in a lab: with the file only in a branch GitHub says «not found on the default branch»; once it has run once in a branch, by a push, it can be started by hand from any branch that has it, and it runs the file of that branch.

## Decision

**A job for each round, one after another, each approved by the author when it begins** (decided by the author). One command for a session, `gh workflow run experiment.yaml -f cluster=aks -f session=1 -f revision=<tag>`: a round is ~3 h 20 min, and a job takes the first round of the session that has something left to do. Three approvals in the first session and two in the second. The pauses fall between rounds, never within a block, which is what is compared a few minutes apart. `campaign.py` learns two things for it, which change nothing of a run: `--round next`, and `--for 5h15m`, which begins no attempt that couldn't end within that time, and leaves the rest for the next job (exit code 3). The other way was a new environment without approval, which Azure would also believe: no clicks, but the bootstrap changes and nobody looks between rounds.

**What was measured is kept in the storage of the state of Terraform, under `campaign/<plan>/`** (decided by the author): each attempt, a `tar.gz` of its directory, and `campaign.json`, each minute while the round goes on and once more at the end. The identity already writes there, the states: no new permission, no change in the bootstrap. Nothing is ever deleted, and the storage keeps each version that is written over for 30 days. It outlives the cluster, so the net may destroy it without taking the results, and the second session goes on from the first. The other ways were the cluster, with the computer of the author downloading it before each destroy, and the artifacts of GitHub, with their action next to the pass.

**Each minute, and not only at the end:** a job that dies loses its last minute, and an attempt that it cut is kept with no end, so it still counts as one of its three ([ADR 0011](0011-order-and-repetition-of-the-runs.md)). The next job cleans what the cut run left in the cluster, as `campaign.py` always has.

**A job `plan`, with no pass, says which commit the rounds run,** with the code of `main`: in AKS, one of the history of `main` (`compare`, in the API of GitHub), and the plan of that commit, with its session and without `[machine]`, which is for kind on a desktop. The jobs round check out that commit, and only it: they run code that went into `main` by a pull request with the CI green, as Azure believes. The tag is that commit.

**The campaign gets the cluster, and nothing else.** [`campaign/pipeline.py`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/campaign/pipeline.py) gets into Azure as the other jobs ([ADR 0030](0030-the-staging-and-the-way-into-the-cluster.md)), writes a kubeconfig of its own with the pass for the cluster, and runs `campaign.py` with that kubeconfig, a home and the path: never the variables of Azure nor of GitHub. The storage is asked by hand, by HTTP: list, read, and write only what a campaign keeps, under `campaign/`.

**The analysis at the end, in a job with no pass** (decided by the author): the last round gives `measures.csv`, small and with nothing of the account, as an output of its job; the job `analysis` runs [`analysis/`](../../analysis/README.md) on it in its own image, writes the report in the page of the run, and keeps it as an artifact with the index and the tables. With the second session, it is the whole campaign.

**Its rules in [`ci/jobs.toml`](../../ci/jobs.toml),** a kind of job of its own, `experiment`: of the environment `azure`, only by hand, to read and to ask for its paper, no code of others, `exec docker run` last, only `campaign/pipeline.py round`, the four secrets of the bootstrap (the state's for the storage), after `plan` and with its commit, one round at a time, and what it may write in the storage, the same as the script's.

**Its rehearsal, with kind inside a machine of GitHub:** the same workflow with `cluster=kind`, no pass and no secret. 4 CPUs, 16 GB and 85 GB of disk (not the 14 that its documentation says): kind, the tools and a session at that commit, and then the runs of the short plan in two rounds, at half the rate, each round from an empty folder with what was kept restored, and one of them cut by its time. Its numbers aren't worth anything.

**Tried before merging** from the branch, once a push to a lab branch had made the workflow known to GitHub.

## Consequences

- **A session needs the author at each round,** to approve it: within 30 days, as GitHub allows, but the cluster costs meanwhile. What stops a session is the same as before: four attempts in a row that don't count ([ADR 0011](0011-order-and-repetition-of-the-runs.md)), and then the next rounds don't run.
- **If GitHub falls, or a job dies,** the cluster waits, at 0.40 € an hour, and the net of the computer is behind ([ADR 0021](0021-a-session-with-the-clock-on.md)). The same command goes on with what is left; the index says when each run was measured, and a long pause shows there.
- **The results aren't public until someone publishes them:** they are in the storage of the state, private, and in the artifact of the analysis only `measures.csv`, the index, the tables and the report.
- **What only the second session says:** that the identity writes and lists in its folder of the storage as it writes the states, that a job of 5 hours keeps its pass for the cluster, and how long a round of AKS really is.
- **Nothing of what is measured changes:** a run is the same, and `campaign.py` only chooses which runs and when to stop. The short plan was repeated in kind.
