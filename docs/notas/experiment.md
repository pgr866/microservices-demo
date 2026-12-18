# The pipeline of the experiment: the campaign from GitHub

The last block of Task 12. The campaign already runs with one command ([`campaign/campaign.py`](../../campaign/campaign.py), [the pilot](pilot.md)); here it is launched from GitHub, a session at a time, so that a session of ten hours doesn't depend on the computer of the author. What was decided is in [ADR 0033](../adr/0033-the-pipeline-of-the-experiment.md); how to run it, in [`campaign/README.md`](../../campaign/README.md#the-pipeline); the fault that it found, in the [catalog](../fault-catalog.md) (68).

## What it is

**A small example.** A session is 10 hours of runs, and GitHub lets a job run for 6. So a session is cut in jobs, and each job is a different machine that starts with nothing: no cluster credentials, no results, no memory of what the job before did. If the first job measured 20 runs, the second has to know them, to go on with the 21st and not measure the first again; and if the first one died at the 15th, the 15th has to count as cut, one of its three attempts, and not be measured again for free.

**A job** is a machine of GitHub that runs some steps and is thrown away. **A pipeline** is a chain of jobs. **An artifact** is a file that a job leaves for later, the way GitHub offers to pass something from one job to the next. **A matrix** is one job written once and run several times, here once for each round, one after another.

**An environment of GitHub** (`azure`) is a name with rules: who approves, from which branch. Azure believes the jobs of that environment, and of no other, by the paper that GitHub signs for each job ([ADR 0020](../adr/0020-the-job-that-gets-into-azure.md)). Each job of the environment waits until the author approves it.

**What the pipeline has to keep, besides the cluster:** the order of the plan, that only what doesn't count is repeated, and at most three times ([ADR 0011](../adr/0011-order-and-repetition-of-the-runs.md)); and the rules of the jobs that have the pass, no code of others next to it and only the code of `main`.

## How it is done

[`experiment.yaml`](../../.github/workflows/experiment.yaml), by hand, with four jobs:

- **`plan`,** with no pass, and with the code of `main`: the revision typed in the form (the tag of the campaign) has to be a commit of the history of `main`, which GitHub says by comparing them; the plan, as it is at that commit, has that session and no `[machine]`, which is for kind on a desktop. It says which commit the next jobs check out, and the rounds of the session.
- **`round`,** a matrix with one job for each round, one after another, each approved by the author when it begins. It checks out that commit and nothing else. [`campaign/pipeline.py`](../../campaign/pipeline.py) gets into Azure as the other jobs, writes a kubeconfig with the pass for the cluster, restores what was measured before, and runs `campaign.py run --round next --for 5h15m`: the first round of the session with something left, and no attempt that couldn't end before the job is cut. Each minute, what changed is kept.
- **`analysis`,** with no pass, at the end: the last round gives it `measures.csv` and the index, small and with nothing of the account, as an output of its job; it runs [`analysis/`](../../analysis/README.md) on them, writes the report in the page of the run, and keeps it as an artifact.
- **`rehearsal`,** instead of the rounds, when the form says kind: below.

**Where what was measured is kept: the storage of the state of Terraform,** in `tfstate/campaign/<plan>/`, each attempt a `tar.gz` of its directory, and `campaign.json`. The identity of GitHub already writes there, the states, so it needs no new permission. The script writes only what a campaign keeps, in its folder, and never deletes; the storage keeps each version that is written over for 30 days. It outlives the cluster: a destroy, by hand or by the net, doesn't take the results, and the second session goes on from the first.

**What the campaign is given: the cluster, and nothing else.** The kubeconfig, a home and the path. Not the variables of Azure, nor the token of GitHub, nor the request for a paper: a script of the experiment that went wrong could do with the cluster what it does, and nothing in Azure.

**`campaign.py` learns two things,** which change nothing of a run: `--round` (a number, or `next`), and `--for`, which begins no attempt that couldn't end within that time and ends with 3, which the next job takes as «go on». A run is the same: the same deploy, the same `k6/run.sh`, the same judge.

## Why so

**Why a job for each round,** and not for each run or for each half of a session. A round is ~3 h 20 min and fits in 6 hours with room for repeats. The pauses between jobs, while the author approves, fall between rounds, never within a block: the four scenarios of a block are compared a few minutes apart, and a round is the block of the analysis ([ADR 0032](../adr/0032-the-analysis-of-the-campaign.md)). A job for each run would be ~70 approvals a session.

**Why approved, each one.** The jobs have the pass of the identity, which may create and destroy the cluster. Without approval, a new environment for the campaign, which Azure would also believe: it changes the bootstrap, and only the second session could try it. Five clicks in two days, and a look at each round before the next.

**Why not artifacts.** A step that runs a command doesn't get the credential with which an artifact is uploaded; only GitHub's own action does (seen in a lab: the runtime of GitHub isn't in the environment of a step). And no code of others goes next to the pass ([ADR 0020](../adr/0020-the-job-that-gets-into-azure.md), [ADR 0030](../adr/0030-the-staging-and-the-way-into-the-cluster.md)): a job with the pass can't upload, and a job that uploads can't get into the cluster. The artifact is only at the end, in the job of the analysis, which has no pass.

**Why the storage of the state, and not the cluster.** The cluster would have kept them for free, but only until it is destroyed, and the computer of the author would have had to download them first, each session; the second session would have begun without the first.

**Why a job `plan` with no pass.** The environment admits only `main`, and the campaign is measured at a tag. A job of `main` that checks out a tag runs the code of the tag next to the pass, and a tag can be put on any commit. So a job that runs the code of `main`, and has nothing to lose, says first that the commit of the tag is in the history of `main`: every line of it went in by a pull request with the CI green. The rounds run only that commit. If the job `plan` ran the code of the tag, the tag would check itself; the CI looks that it doesn't.

**Why each minute.** A job can die without warning: GitHub falls, the machine is lost. What it measured until its last minute is kept, and the run that was going on is kept with no end, so it counts as cut: one of its three attempts, as [ADR 0011](../adr/0011-order-and-repetition-of-the-runs.md) wants. Otherwise, dying in the middle of a run that looks bad would be a way to have it again for free. What the cut run left in the cluster, its load and its fault, the next job cleans, as `campaign.py` always has.

## How a workflow is tried before it is in main

**The documentation of GitHub says that a workflow started only by hand has to be in the default branch.** Tried in a lab, the night of 17 December 2026, with a workflow that only says its version:

1. With the file only in a branch, `gh workflow run --ref <branch>` gets «not found on the default branch».
2. The same file with `on: push` for that branch: a push runs it once.
3. From then on, `gh workflow run --ref <branch>` runs it, with the file of that branch (its third version, not the one that the push ran), and also from another branch that has it and never ran it.

So GitHub knows a workflow by its path once it has run anywhere. The pipeline was rehearsed from its branch, after a push to a lab branch with a workflow of the same path. **That only works for the rehearsal:** the jobs of the environment `azure` run only from `main`.

**An invalid file is said as a missing trigger.** In the same lab, a workflow with a `: ` inside a text without quotes was refused with «Workflow does not have 'workflow_dispatch' trigger», when it had it. `actionlint` said what it was. So, before starting one by hand, the CI, or `actionlint`.

**The output of a matrix, one job after another.** Each round writes `measures.csv` as an output of its job, and the analysis reads `needs.round.outputs`, one value for all of them. Tried in the lab with three jobs that end in another order than they begin: with `max-parallel: 1` they ran 1, 2 and 3, in that order, and the job after saw what the third had written.

## How it was tried

**In the CI** (`ci/checks.py experiment`, against [a GitHub, an Azure, a storage and a campaign](../../ci/fake_experiment.py) that aren't there):

- **`plan`,** yes as it has to be, and no to 11 things: a revision out of the history of `main`, one that went another way, one that isn't there and one with a command in it; no revision in AKS; a file that isn't a plan, one out of `campaign/`, one that isn't in that commit, one with `[machine]`, a session that the plan doesn't have, something that isn't TOML.
- **A round,** yes as it has to be, and no to 13 things: another branch, nobody who approves, no cluster, a cluster that doesn't take the pass, no secret of the state, another commit than `plan` checked, the storage that refuses, something else in the storage, a run kept that leaves its folder, a campaign that can't go on. And yes, with a warning, to a round with runs missing and to one whose time was up. What was measured kept while the round goes on, and when it is cut; what was kept before not written again; nothing of the account in what it says; the campaign with only the kubeconfig, a home and the path.
- **What it may write in the storage,** and only that: a state of Terraform, a name with `..`, a delete or another file are refused before anything is asked.
- **What `campaign.py` chooses:** the next round with nothing done, with a round tried three times, with a run left, with everything tried; when it stops for the time; and that it ends with 2 when it breaks.
- **The rules of the job `round`** in [`ci/jobs.toml`](../../ci/jobs.toml), and 14 ways of giving it more than it needs, each noticed: out of its environment, by a push, able to write the repository, with the artifacts of GitHub next to the pass, without `exec`, running `kubectl` by itself, with what is typed in its command, checking out the revision and not the commit of `plan`, not waiting for `plan`, a `plan` that checks with the code of the revision, two rounds at once, without the storage, also in kind, and a `plan` with the pass.
- **Every image of the tools by its digest, and what they download by its hash,** now also those of the pipeline and of the analysis.

**Broken on purpose, one piece at a time, with a copy:** 20 pieces, each one with the check that had to notice it and what it said.

| Broken | Said by |
|---|---|
| The campaign gets every variable of the job | `experiment`: it gets `ACTIONS_ID_TOKEN_REQUEST_TOKEN`, `ARM_CLIENT_ID`… |
| Nothing kept while the round goes on | `experiment`: kept once, with `done.json` |
| A run restored without looking where it goes | `experiment`: no «isn't of its run» |
| Any write in the storage | `experiment`: «would do PUT cluster.tfstate». The first time, nothing: the check broke instead of saying no, and was put right |
| A revision that isn't in `main` | `experiment`: no «isn't in the history of main» |
| A plan for a desktop | `experiment`: no «[machine]» |
| Nothing kept when it is cut | `experiment`: what it measured isn't kept |
| What the campaign says, without `public.py` | `experiment`: 3 identifiers of the account in a public log |
| The kubeconfig left behind | `experiment`: left in `/tmp/experiment-…` |
| A campaign that can't go on taken as a round that ended | `experiment`: it ends with 0, and not 1 |
| Nothing restored | `experiment`: what was measured before isn't there for the campaign |
| The next round, always the first | `experiment`: the next round is 1, and not 2 |
| An attempt begun whatever the time | `experiment`: an attempt of 210 s with 60 s left fits |
| `campaign.py` ending with 1 when it breaks | `experiment`: a job would take it for a round that ended |
| A time that is up caught as a break | `experiment`: when its time is up it ends with 2, and not 3. Before that check existed, only the rehearsal in GitHub saw it |
| A round that checks out the revision | `jobs`: it checks out what `plan` didn't check |
| Two rounds at once | `jobs`: one after another |
| The image of the pipeline without its digest; kind downloaded without its hash | `workflows` |
| `ci/jobs.toml` saying another thing than the script | `jobs` |

## Tried for real

**With kind inside a machine of GitHub,** three times, from the branch ([the run that passed](https://github.com/pgr866/microservices-demo/actions/runs/50198001815)):

- **The first,** every run not valid with «no objects passed to create», and after four in a row the round said no and the job ended red, with what it had measured kept: `envsubst` wasn't in the image ([fault 69](../fault-catalog.md#69-a-command-that-isnt-there-passes-nothing-on)).
- **The second,** the first round whole, and the job of 12 min stopped by its time as it had to, but ended with 2, «the campaign couldn't go on», instead of 3: the fix of fault 68 caught the time that is up too.
- **The third, all of it:** kind, the tools and a session at that commit in 9 min; the first round, six runs valid at the first try; the job of 12 min, two runs and then its time up, green; the next job restored the eight that were kept and ended the second round; the last one found nothing left to do; and the job `analysis` read the two rounds and said what two can't. 12 of 12 valid, no attempt repeated, 1 h in all.

**Its numbers aren't worth anything,** but one thing shows: with 4 CPUs shared by five nodes, the new pod of B and D took 8 to 10 s to be ready, twice the laptop, and B served the user again after ~9 s instead of ~4.

**The short plan, in kind on the computer of the author,** with the commits of the pipeline (the options of `campaign.py` and the fix of fault 68), twice: every run valid at the first try both times. A and B served the user again after 3.7 and 3.9 s, and after 2.9 and 5.6 s; C and D didn't notice; Kyverno, 6.0 and 22.7 ms with the new pod in B and D, and 14.5 and 6.7 ms; the intruder in A and not in B. As in the short plans before. The first time, its second run was stopped by `campaign.py` itself, which doesn't measure with changes that aren't in a commit: the notes were being written in the same checkout. The same command went on from another one.

## How it fails

| What happens | What is seen | What there is against it |
|---|---|---|
| A list that is empty, read with `--ignore-not-found` ([fault 68](../fault-catalog.md#68-an-empty-list-taken-for-none)) | `scenario.py` breaks while a scenario comes up, and Python ends with the 1 that means «runs missing» | Lists read without it; `campaign.py` ends with 2 when it breaks, and the CI looks |
| A command that the desktop has and the image doesn't ([fault 69](../fault-catalog.md#69-a-command-that-isnt-there-passes-nothing-on)) | Every run not valid, «no objects passed to create»; four in a row stop the round | The image checks, when it is built, every command that the scripts run |
| A job that dies | The last minute is lost; the run that was going on, cut | Kept each minute; the next job cleans and goes on |
| GitHub pauses the workflows of the fork | The next round doesn't start, without a word | Its page of Actions; the net of the computer |
| The author doesn't approve the next round | The cluster waits, and costs | Up to 30 days, says GitHub; the net, at its time |
| A tag on a commit that isn't in `main` | `plan` says no, and no round runs | `compare`, with the code of `main` |
| A plan of the desktop in GitHub | `plan` says no | `[machine]` refused |

## What only the second session and the campaign say

- **That the identity writes and lists in its folder of the storage** as it writes the states, and that the storage takes a `tar.gz` of each run.
- **That the pass of the cluster lasts a round:** a job of 5 hours, with the pass taken at its beginning.
- **How long a round of AKS really is,** and so whether one fits in a job with room for its repeats.
- **That the approval of each round,** in the page of the run, is what the author expects: the jobs of a matrix of an environment.
- **That the job `analysis` reads a campaign of five rounds** in two sessions: in the rehearsal it read two rounds of one.

## Pending

- **In the second session,** the short round as the campaign will be, launched with this pipeline (`terraform/README.md`, step 7).
- **The net in GitHub** before the campaign (Task 11), with the one of the computer as the second.
