# 0018. Terraform: a folder for what lives and dies together, and no plan in the pull requests

- Status: Accepted; the tests went on 2026-12-28: they said that the files say what they say, and the author reads the plan
- Date: 2026-12-04

## Context

Terraform writes down what it created in a file, the state, and `terraform destroy` deletes all that is in it. The cluster costs 0.40 € an hour and is destroyed at the end of each session; the images that the campaign measures have to outlive it; the state can't be in what it says how to delete; and the warning of what is spent has to be there while the rest comes and goes.

Argo CD is installed from Terraform too, with three files of objects whose kinds don't exist until Argo CD does, in a cluster that doesn't exist either.

Azure has to let in two: the author, who is the owner of the subscription, and GitHub Actions, later, to create and destroy the cluster (Task 11). The directory of people is the university's: no groups can be created in it.

## Decision

**One folder, with its own state, for each thing that lives and dies on its own:**

| | Lives | If it can't be created |
|---|---|---|
| `bootstrap.sh`: the services turned on, the storage of the state, the identity of GitHub and two empty groups | Always, for cents | Nothing else can |
| `budget`: the warning at 50 and 80 % of the credit | Always, free | Nothing else notices |
| `registry`: the images | From the session that needs them, at 0.15 € a day | There is a cluster without images |
| `cluster`: the network and the three machines | One session | |
| `argocd`: Argo CD and its three files | As long as the cluster | The cluster can be destroyed all the same |

**The bootstrap is a script with `az`,** because Terraform needs the state to begin. It also makes the groups, and gives the permissions inside of them: nobody but the owner has any over the whole subscription.

**Argo CD, apart from the cluster, and in one pass.** Apart, because Terraform would have to be told how to enter a cluster that doesn't exist, and because an application that doesn't want to go would keep three machines on. In one pass, because the three files are given to Helm as packages, and Helm doesn't ask the cluster for their kinds until it applies.

**GitHub comes in with a managed identity,** a resource of the subscription and not an application of a directory that isn't ours. It has no password: Azure trusts what GitHub signs, if it is this repository, by its number, and a job of the environment `azure`, which the author has to approve and where only `main` gets in.

**Who may do what in the cluster is a permission of Azure over its group,** given once by the bootstrap to the two of them. Not to a group of the directory, and the password that a cluster has by default is off.

**The plan isn't commented in each pull request,** as AGENTS.md asked. With the cluster destroyed, which is almost always, it would say «create everything» whatever changed. To make it, the pull requests would have to get into Azure, and to comment it, to write in the repository: today the CI only reads. And a plan prints the numbers of the account in a public log. What it would say is said by the tests, which plan with an Azure that isn't there, and by a list of what each folder creates (`ci/terraform.toml`). The real plan goes in the pipeline that creates the cluster, just before it does, where somebody has to approve it (Task 11).

## Consequences

- `terraform destroy` in `cluster` can't take the images nor the state. The CI fails if something that has to outlive the cluster gets into its folder.
- The state has a lock, versions and 30 days to bring back what is deleted. If it were lost, what is in Azure would go on costing and Terraform would know nothing of it: the groups are there to find it, and everything of a session is in two of them.
- The identity of GitHub can give permissions, because the cluster needs two: one over its network and one to download images. It can only give those two, only to machines, and only inside of its two groups.
- What the tests say is what we believe of Azure. Whether it accepts it, only the first session says.
- Two folders to apply in each session, in order, and two to destroy.
