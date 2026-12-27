# 0021. A session with the clock on applies only the plan that was checked, and a net destroys it at its limit

- Status: Accepted; for the identity of GitHub, which has no second factor, what takes its place is in [0031](0031-the-pipeline-that-creates-and-destroys.md); without the pretended Azure in the CI since [0038](0038-the-tools-check-and-sign.md); the author reads the plan, and the net is one command, since [0039](0039-azure-with-terraform-and-a-few-commands.md)
- Date: 2026-12-05

## Context

The steps of the first session ([`terraform/README.md`](../../terraform/README.md#a-session)) were written for somebody who reads each plan and types «yes». Read in a hurry, that yes approves whatever the plan says. And the session isn't always run by who reads: the commands may be launched by a program, or by somebody else, while the author is away.

With the machines on, the worst that can happen isn't a «no» but a cluster that nobody remembers: 0.40 € an hour, ~290 € a month, the whole credit in nine days. The warning of what is spent arrives 8 to 24 hours late ([ADR 0018](0018-terraform-by-what-lives-together.md)), and a session without the second factor can create and can't delete.

## Decision

**Each plan goes to a file, and only that file is applied.** The file is outside the repository, since it has the identifiers of the account, and it is deleted at the end. Before applying it, what it would do is compared with [`ci/terraform.toml`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/ci/terraform.toml) to create, and with the state to destroy, in number and by name. The author says yes once, to the cluster, having seen the summary; the registry, Argo CD and destroying were authorized before, if their plan is the one that was expected.

**The second factor is looked at in the pass, before anything is created,** and in a pass asked for again for another service. A new pass is what destroying will use, an hour later.

**A net, outside of whatever runs the session.** A timer of the computer's own system destroys Argo CD, the cluster and the registry when the machines have been on for the time that was fixed (two hours), and then asks Azure whether anything is left ([`azure/left.py`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/azure/left.py)). Until then it keeps the computer from going to sleep; after a restart, it goes off at the next login if its time has passed. It is tried for real before anything is created, when it has nothing to destroy, and taken away at the end.

**Not in Azure, nor in GitHub.** A net in Azure would be one more thing that is created, with a permission to delete, which would also have to be tried and taken away. The identity of GitHub hasn't destroyed anything yet.

**The way out if the net fails is written before:** the portal, from any device, deletes the cluster, and then the registry.

## Consequences

- In the first session the net was armed for two hours and the cluster was destroyed after 56 minutes. It was never needed, and it was seen to work.
- The net needs this computer on and with the network. With it off, there is the portal, and the limit of the account.
- The plan that is checked and the net were scripts of that day, outside the repository. For the second session they go into it, or into the pipeline of the infrastructure, which has to do the same: plan, compare, apply that plan ([ADR 0020](0020-the-job-that-gets-into-azure.md)).
