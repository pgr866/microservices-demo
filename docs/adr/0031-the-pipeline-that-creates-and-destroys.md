# 0031. The pipeline of the infrastructure creates and destroys: the author approves the summary, and only that plan is applied

- Status: Accepted. Changes [0020](0020-the-job-that-gets-into-azure.md), where nothing that Terraform was told changed Azure, and [0021](0021-a-session-with-the-clock-on.md) for the identity, which has no second factor; the CI doesn't keep `ci/jobs.toml` since [0038](0038-the-tools-check-and-sign.md)
- Date: 2026-12-17

## Context

Since [ADR 0020](0020-the-job-that-gets-into-azure.md) a job of GitHub gets into Azure without a password, says what its identity may do and plans the cluster, without creating anything. It said then that creating and destroying would come later: that the job would plan again, and create only if the list were the same. Since [ADR 0030](0030-the-staging-and-the-way-into-the-cluster.md), [`azure/infra.py`](../../azure/infra.py) also knows how to get into the cluster of AKS from a job, which is what Terraform needs to install Argo CD.

Decided before this branch: by hand, approved, from `main`, never when something is merged; the plan doesn't leave the job, and what is applied is compared with the same code as [`terraform/session.py`](../../terraform/session.py); the cluster and Argo CD, never the warning of what is spent; and in the second session the pipeline creates and destroys, with the net of the computer of the author behind ([ADR 0021](0021-a-session-with-the-clock-on.md)).

Three things were in the way:

- **When the author approves.** An environment of GitHub asks for an approval before each job, and the plan is made in the job: with one job, the author approves before seeing anything.
- **Argo CD deleted what it wrote by itself with `kubectl` on the computer that destroys** (a `local-exec` of Terraform). The image of the job has no `kubectl`, and changing [`ci/Dockerfile`](../../ci/Dockerfile) builds and signs the images again. And a command that Terraform runs in the job runs next to the pass of Azure.
- **The second factor.** [`session.py`](../../terraform/session.py) doesn't plan without it, because a policy of the university lets the author create without it and refuses to delete. The identity has none.

## Decision

**Two jobs to create, and two approvals** (decided by the author). The job `plan` asks the questions and, to create, plans the cluster, compares it with [`ci/terraform.toml`](../../ci/terraform.toml) as `session.py` does (what is already there it leaves, so that a create cut halfway is repeated), and writes its summary: what it would add, the version, the region, the zone and the machines. The author reads it and approves the job `create`, which plans again, and applies only if its summary is the same as the one that was approved and the list of `ci/terraform.toml`, and only that plan, from a file that the same process made and compared. The summary goes from one job to the other, and not the plan, which has the numbers of the account. Then the job gets into the cluster, and plans, compares and applies Argo CD at the revision that was asked for. **Destroying is one job:** Argo CD and the cluster, each only if its plan deletes what its state has; when Argo CD doesn't go, it says what holds it and goes on to the cluster, which takes it with it. Terraform is told `init`, `plan`, `show`, `state list` and `apply` of that file, never `destroy`, `-auto-approve` nor `-target`: what ADR 0020 said would have to change, on its two lists, the script's and `ci/jobs.toml`.

**A Job inside the cluster deletes what Argo CD wrote by itself** (decided by the author): a hook of Helm, before the projects go, with the `kubectl` of the CI by its digest and an account that may only list and delete applications. The same from the computer of the author, the net and GitHub, and nothing that Terraform runs on any of them. Argo CD is 4 things now, and not 5.

**Terraform gets into the cluster with a kubeconfig written with the pass** (decided by the author), in a home of its own for the process, under the name that [`terraform/argocd`](../../terraform/argocd/versions.tf) looks for, and deleted at the end. Nothing of Terraform changes: from the computer of the author it is kubelogin that is there. Before Argo CD, the job waits until the cluster takes the pass: a permission over a cluster born a minute ago may take a while to count.

**What takes the place of the second factor, for the identity.** Azure demands it of people, not of identities: «Workload identities, such as managed identities and service principals, aren't impacted» ([Microsoft](https://learn.microsoft.com/en-us/entra/identity/authentication/concept-mandatory-multifactor-authentication)). What it protected against, a pass that creates and can't delete, is read before creating: a question looks at whether the roles of the identity let it create and delete each kind of thing of the cluster. What a policy of Azure says of a delete isn't in those roles, and only doing it says it: that is what the net of the computer of the author, with its second factor, is behind for. That it is the author who acts is now the approval in GitHub, which is worth what the author's sign-in in GitHub is worth.

**What it says once it has destroyed: what it sees.** The cluster, what is in its group, and how many CPUs and public addresses Azure counts as used in its two regions, asked for up to 5 min. The job ends in green if all of that is nothing, and says that whether nothing is left only the author sees, with [`azure/left.py`](../../azure/left.py): the group of the machines and the rest of the subscription, the identity doesn't see ([ADR 0020](0020-the-job-that-gets-into-azure.md)). The net of the computer is taken away after that, not after the job.

**Its rules in `ci/jobs.toml`:** the three jobs of the kind `azure`, of the environment `azure`, only by hand, to read the repository and ask for their paper, no code of others, `exec docker run` last, only `azure/infra.py` with the command of each one and what Terraform may be told for it, and what is typed in the form by the environment. `create` waits for `plan`, takes from it what was approved, and runs only when creating is asked for.

## Consequences

- **The author's yes is still after the summary,** as from the computer in ADR 0021, and a plan with the same names and other values, which the list would let through, is stopped by it.
- **Its permissions are the same,** those of the bootstrap. Whether they are enough to create and destroy is only said by doing it, in the second session, with the net of the computer armed and `session.py` behind.
- **Tried against what isn't there:** a Terraform and an Azure of lies, in 17 ways, among them a create cut halfway that is repeated, a plan that changes once approved, a permission that is missing halfway and a destroy cut that is repeated; and 15 ways of giving its jobs more than they need. And against a real cluster, a kind of its own: the code of the job installed and destroyed Argo CD from its image, without `kubectl`, with a token in place of the pass ([fault 66](../fault-catalog.md#66-a-hook-that-fails-says-only-its-name)).
- **Nothing of what is measured changes:** the cluster of Terraform is the same, and Argo CD is installed in the same way; only how it goes.
