# The pipeline of the experiment: the campaign from GitHub

The campaign runs with one command ([`campaign/campaign.py`](../../campaign/campaign.py), [the pilot](pilot.md)); here it is launched from GitHub, a session at a time, so that ten hours of runs don't depend on the computer of the author. What was decided is in [ADR 0036](../adr/0036-the-campaign-in-two-scripts.md); how to launch it, in [`campaign/README.md`](../../campaign/README.md#from-github).

The first version was a script of our own of 545 lines, with its image and a rehearsal inside a machine of GitHub, which passed on 18 December 2026. It was replaced before it was ever used in Azure: this one does the same with what Microsoft and GitHub already have. The first one, and how it was tried, is [in git](https://github.com/pgr866/microservices-demo/blob/e6da8edb/docs/notas/experiment.md).

## What it is

**A job** is a machine of GitHub that runs some steps and is thrown away. GitHub lets it run for 6 hours, and a session is 10. So a session is cut in jobs, one for each round, and each one starts with nothing: it has to get into the cluster, and to know what the ones before measured.

**A matrix** is one job written once and run several times, here once for each round, one after another. **An environment of GitHub** (`azure`) is a name with rules: who approves, from which branch. Azure believes the jobs of that environment, and of no other, by the paper that GitHub signs for each job ([ADR 0020](../adr/0020-the-job-that-gets-into-azure.md)).

## The steps of a round

[`experiment.yaml`](../../.github/workflows/experiment.yaml), by hand. The author approves each round when it begins.

1. **The code of the tag,** which has to be in the history of `main`: its scripts are going to run next to the pass of Azure, and a tag can be put on any commit.
2. **Into Azure,** with `azure/login`: the paper of GitHub for a pass, without any password.
3. **Into the cluster,** with a pass that lasts 24 hours.
4. **What was measured before,** downloaded from the storage of the state of Terraform.
5. **The round:** `campaign.py run <plan> --round N`, the same command as on the computer of the author.
6. **What was measured, kept** in that storage, also if the round was cut.
7. **What it says so far:** the report of the analysis, in the page of the run.

## Why so

**Why a job for each round.** A round is ~3 h 20 min and fits in 6 hours. The pauses, while the author approves, fall between rounds and never within a block, whose scenarios are compared a few minutes apart. And the author looks at each round before the next.

**Why the storage of the state,** and not the artifacts of GitHub: in a public repository, anybody with an account can download an artifact, and the files of the runs name the machines of the account. The storage is private, the identity of GitHub already writes there, and it outlives the cluster, so the second session goes on from the first.

## How a workflow is tried before it is in main

The documentation of GitHub says that a workflow started only by hand has to be in the default branch. Tried in a lab: it is enough that it has run once in any branch, by a push. From then on, `gh workflow run --ref <branch>` runs it, with the file of that branch. But the jobs of the environment `azure` run only from `main`.

An invalid file is said as a missing trigger («Workflow does not have 'workflow_dispatch' trigger»). `actionlint`, in the CI, says what it really is.

## How it fails

| What happens | What is seen | What there is against it |
|---|---|---|
| A round is cut, or gets to its time | The job in red | What it measured is kept. «Re-run failed jobs» goes on from there, and the run that was cut is one of its three attempts |
| The machine of GitHub dies | The job in red, and nothing kept of that round | The round again: up to 3 h 20 min |
| Runs missing after three attempts | The job in red, and the report says which | The author decides whether to approve the next round |
| A command that the scripts need and the machine doesn't have ([fault 69](../fault-catalog.md#69-a-command-that-isnt-there-passes-nothing-on)) | Every run not valid; four in a row stop the round | The job installs `envsubst`, the only one that isn't sure to be there |
| GitHub pauses the workflows of the fork | The next round doesn't start, without a word | Its page of Actions; the net of the computer |
| The author doesn't approve the next round | The cluster waits, and costs | The net, at its time |

## What only the second session says

Said on 29 December 2026 ([how it went](azure-session.md#the-second-session)):

- **The job works:** seven runs in a row, kept in the storage and with their report in the page of the run.
- **How long a round of AKS is:** those seven, 58 min where the plan says 54, and 68 with the one that was repeated. The rounds of the campaign, ~3 h 20 min in the plan, will be some 4 min longer for each hour.
