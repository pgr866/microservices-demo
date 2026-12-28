# 0039. Azure with Terraform, two short workflows and one script

- Status: Accepted. Replaces how [0019](0019-the-questions-of-a-session.md), [0020](0020-the-job-that-gets-into-azure.md), [0021](0021-a-session-with-the-clock-on.md) and [0031](0031-the-pipeline-that-creates-and-destroys.md) are done, and how the job of [0030](0030-the-staging-and-the-way-into-the-cluster.md) deploys. What is created, who approves it, and that no password is kept don't change
- Date: 2026-12-27

## Context

Around some 300 lines of Terraform there were 3,500 of scripts: the questions of a session (1,312), what GitHub does in Azure (885), the net (349), the staging (318), the steps from the computer of the author (304), the bootstrap (175), and what is left in Azure (184). The author has to defend it, and asked for what isn't needed to go.

- **The questions were answered** in the first session: 23 yes and 2 no, none of them to do again.
- **The pipeline of the infrastructure had run six times,** and never created anything. `experiment.yaml` already got into the cluster with an action and four commands.
- **The net had only gone off with nothing to destroy.**

## Decision

**Terraform runs as it is.** [`infra.yaml`](../../.github/workflows/infra.yaml) installs it with the action of its authors and runs `plan`, `apply` and `destroy`. Terraform changes the paper of GitHub for a pass of Azure by itself; `azure/login` does it for the commands that get into the cluster.

**Two approvals to create, as before:** the author reads the plan in the log of `plan`, and approves `create`. One to destroy.

**The plan is shown, in a public log.** It was hidden, and compared with a list. GitHub hides the numbers of the subscription, the directory and the identity, and the name of the storage of the state, since they are secrets of the environment. What isn't hidden are the numbers of what is created, which go with the cluster and open nothing; and an error of a locked state says the name of the user and of the computer that hold it.

**Argo CD isn't destroyed on its own.** It goes with its cluster, and all that it deployed. The next time, Terraform sees that it isn't there and installs it. So neither the Job that deleted its applications is needed, nor a module apart, nor a small kind to try it.

**The staging is three commands of `kubectl`** ([`staging.yaml`](../../.github/workflows/staging.yaml)): ask Argo CD to sync scenario B at the last commit of the pull request of the digests, wait for its tests, and delete it. It waits for a round of the campaign, since both are in the same group of GitHub.

**The net is one command,** `systemd-run`, that runs `terraform destroy` at a time ([the steps](../../terraform/README.md#a-session)). There won't be another one in GitHub.

**The questions go, and their answers stay** in [the note of the session](../notas/azure-session.md#what-aks-answered) and, one by one, [in git](https://github.com/pgr866/microservices-demo/blob/e6da8edb/azure/answers/aks-2026-12-05.json). The short round of the second session tries almost all that they asked: the four scenarios, the faults, the neighbor and the intruder. Its scripts refuse a run that isn't what was asked for.

**The bootstrap stays, with half of its lines:** `az` leaves as it is what is already there, so it isn't asked first.

## What is lost

- **The plan compared with a list.** The author reads it.
- **What exactly fails in AKS.** The short round would fail, and the reason would have to be looked for by hand.
- **How often a new pod waits for its signature with three copies of Kyverno,** which was a question of its own. The number of H4b says it in each run with a pod-kill in B and D.
- **A net that outlives a restart,** and that keeps the computer awake. A cluster that is forgotten costs some 10 € a day; the email of the budget comes at 50 and 80 % of the credit, and the limit of the account stops it.
- **A staging that fails at once** when the admission refuses a pod: it waits up to 15 min.

## Consequences

- From some 5,600 lines in `azure/` and `terraform/`, with their tests, lists and answers, to some 850. What has to be read to defend it: three folders of Terraform, two workflows and the bootstrap.
- **Tried without Azure:** the commands of the staging, on kind: B up, 81 things right in its tests and nothing left, in 2 min. Argo CD, installed by Terraform on a small kind, its cluster deleted behind it, and installed again on a new one. The bootstrap, twice against the pretended Azure of before: the same permissions as the old one, letter by letter, and nothing changed the second time. And the net, at its second, with a harmless command.
- **The first real run is the second session,** as it was going to be: nothing of GitHub had ever created nor destroyed anything in Azure. The plan can be asked for before, for free.
