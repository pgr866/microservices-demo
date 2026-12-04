# Terraform and Azure, without creating anything

The infrastructure of the experiment, written, reviewed and tried as far as it can be without an account (Tasks 5 and 7), and then against the real one, [without spending its credit](#and-then-with-the-account). Here, how Terraform thinks, what a cluster of AKS is inside and who does what in it, how GitHub gets into Azure without a password, what can be known of an infrastructure before it exists and what can't, and where it fails without a word. Why it is so, in ADR [0017](../adr/0017-three-machines-in-aks.md) and [0018](../adr/0018-terraform-by-what-lives-together.md); how it is used, with the steps of the first session, in [`terraform/README.md`](../../terraform/README.md).

## How Terraform thinks

**You write what there has to be, not what has to be done.** A folder says: a network, a cluster, two kinds of machines. Terraform compares three things: what is written, what it remembers having created, and what there is in Azure. The difference is the **plan**, and `apply` does it. Applying twice without changing anything does nothing.

**What it remembers is the state,** a file with each thing that it created and its number in Azure. Without it, Terraform wouldn't know that this network is the one of line 12.

- **It is kept outside,** in a storage of Azure, because two have to find it: this computer and, later, GitHub. And outside of git, because it has the identifiers of the account.
- **It is locked while somebody writes it.** Two `apply` at once would each write down only half of what there is.
- **If it is lost, nothing is deleted.** What is in Azure goes on running and costing, and Terraform, which remembers nothing, would want to create it all again. That is why each version is kept, why what is deleted can be brought back for 30 days, and why there is a lock on its group.

**`destroy` deletes what is in the state of that folder.** Nothing more: what Azure or somebody made apart stays. And nothing less: whatever is there goes. So what has to outlive the cluster has to be in another folder, with another state. That is the whole design:

| Folder | Lives | Costs |
|---|---|---|
| `bootstrap.sh`: what Terraform needs to begin | Always | Cents a month |
| `budget`: the warning of what is spent | Always | Nothing |
| `registry`: the images | From the session that needs them | 0.15 € a day |
| `cluster`: the network and the machines | One session | 0.40 € an hour |
| `argocd`: Argo CD, which brings the rest from git | As long as the cluster | Nothing |

**The provider is another program,** the one that knows Azure, with its own version. Its version 5 changed names and defaults: most of what one finds is written for the 3 or the 4. The exact version is fixed, and its fingerprint is in git.

## A cluster of AKS, inside

**Microsoft has the head.** The API server, etcd, the scheduler and the controllers run in machines that aren't ours: free in the basic kind, with no guarantee, and out of reach. There is no node to enter, and their metrics may not be there (Task 14).

**We have the machines,** which are normal ones, in a second group that Azure makes and deletes with the cluster. They are what is paid for.

**In between, Microsoft puts pods of its own in our machines:** Cilium, the DNS, what connects them with the head. On a machine of 2 CPUs, 100m are kept for the system and those pods reserve 240m, and 594m more in the one that has no taint. Of the 2 CPUs of the third machine, 1,066m are left for us.

**What is ours:** the network, how many machines and which, the versions, who comes in and what is installed.

**What is paid for,** with the prices of 4 December 2026 in Spain Central: the three machines, 0.376 € an hour; the balancer through which they go out to the internet, 0.023; and its public address, 0.005. In all, **0.40 € an hour**: ~1.20 € the first session, with its registry; ~2.50 the second one; ~8 the campaign of 20 hours. The registry, 4.60 € a month. Less than 20 € of the 83 that there are.

**Who may look inside isn't who may delete it.** The owner of the subscription creates and destroys a cluster, and by default can't list its pods: what is inside is another permission. Here it is given over the group that the cluster will be in, before it exists. Given with the cluster, it takes up to five minutes to count, and the first thing that Terraform does after creating it is to get in.

## How GitHub gets in without a password

A password kept in GitHub is a password that can be stolen, and that somebody has to change. Instead:

1. Each job of GitHub can ask GitHub for a signed paper that says who it is: this repository, this environment.
2. In Azure there is an identity, with its permissions, that trusts what GitHub signs **if it says exactly that**.
3. Azure changes the paper for a pass that expires.

Nothing is kept anywhere. But everything hangs from what «exactly that» says, and two things in it would have gone wrong:

- **The format changed in July 2026.** The repositories created since then sign with their number (`repo:owner@1/name@2`), and this one is of September. With the name alone, as most examples have it, Azure would say no. The script asks GitHub how it signs for this one.
- **«Only protected branches» lets in any branch here.** The environment `azure` asks the author, and has to admit only `main`. The option that GitHub has for that looks at an older way of protecting a branch; with the one that is used here, it finds none, and then everybody may. `main` goes by its name.

What that identity may do is five things ([`ci/terraform.toml`](../../ci/terraform.toml)), none over the whole subscription. The one that gives most is that of giving permissions to others, which the cluster needs twice. It is bounded: it may only give those two, and only to machines.

## What can be known without creating anything

| What | With what | What it is worth |
|---|---|---|
| Each argument exists, and has a value that it takes | `terraform validate`, with the exact provider | It is the provider itself that says it. The first time it found a missing one |
| It says what was decided | `terraform test`, with an Azure that isn't there | That nobody undoes it without noticing: the taint, the zone, that nothing updates itself |
| What can't be had is refused | The same, asking for it | That the message comes before the plan, and not after ten minutes of creating |
| What each folder creates | The plan of those tests, against a list | That what has to last isn't in what is destroyed, and that no permission is added on the way |
| The bootstrap can run twice | The script itself, with an `az` that only remembers | That the second time it creates nothing, and that it gives those permissions and no others |
| It fits | What is reserved, added up by machine | That no pod stays waiting. Checked against a real scheduler |
| No known mistakes | Trivy | Little: see below |
| Argo CD goes up and down | `kind` | All of it: it is the same module |

**An Azure that isn't there says yes to everything.** Those tests compare what is written with what we decided, and both were written by the same people. They say nothing of whether Azure would take it. What they are for is the day that somebody changes a line.

**Trivy or checkov.** Both look for known mistakes in Terraform, and neither was very useful. Trivy found five things and checkov twenty, all of them decided: without paid extras, with the door of the cluster on the internet because GitHub has to reach it. Then eight real mistakes were put in, one by one. Trivy noticed two, checkov four, and neither of them the cluster as the owner of everything, a public address on each machine, or the back door that runs commands. Those are in the tests now. Trivy stays, which was already in the CI and is one file; checkov is 830 MB. As with `kube-linter`, there are no exceptions: a list of the five that it has to find, with the reason. `tflint` stays out: what it adds is style, and it stopped with an error in one of our lines.

**Given an empty folder, the three say that everything is fine.**

## Tried on kind

The module of Argo CD was applied and destroyed on a small `kind` of its own, with one node that offers the CPU that the third machine of AKS leaves.

- **Up, in one pass:** Argo CD in half a minute, and every tool healthy 3 min and a half later.
- **Again, without changing anything:** nothing was touched, neither in Terraform nor in the cluster.
- **Down, in 48 s,** with nothing stuck. And up and down once more, cut halfway with Ctrl+C: repeated, it went on from there.
- **The cluster deleted behind its back, and another one in its place:** the next `apply` saw that nothing was there and installed it.

What it found, and no test had seen:

- **Argo CD writes a project by itself when it starts,** the default one, which lets an application do anything. Helm refuses to touch what it didn't create, and the first pass stopped there.
- **Two of the six applications of the scenarios outlived the one that holds them,** each time. Without Argo CD, they would have stayed for good, and their namespace with them. They are deleted before.
- **With what was reserved until now, Kyverno never started:** no CPU left to reserve. Terraform had said «Apply complete!» eight minutes before.

And with a real scheduler and two machines made up for it, scenario D and the noisy neighbor fit in the two of the shop with 30m to spare, the same that the sum says.

## And then, with the account

On 4 December 2026, with the author signed in and the second factor. The bootstrap and the warning of what is spent, which cost cents, were created; the rest was only asked.

- **The bootstrap worked the first time,** in 8 min, and created nothing the second, in one. The Azure that only remembers had said so.
- **The disk fits:** the cache of both machines is 50 GB exactly, and both are offered in the three zones, in both regions.
- **Three public addresses,** and two are needed.
- **The warning is accepted,** and its second plan was empty.
- **The real plan:** 7 to add in the cluster and 1 in the registry, whose name is free.
- **The warning was in the wrong currency.** It said 91, which is the credit in dollars, and Azure counts what is spent in euros, 83. It would have warned at 55 and at 88 %. No test could have told: for an Azure that isn't there, 91 is a number like any other.

## What isn't known until something is created

- **If there are machines free that day.** The limit says how many may be had, not that there are any.
- **If the permissions are enough,** above all those of the identity of GitHub, which hasn't got in yet.
- **The system of the machines.** It is the newest that Azure has that day, and it can't be chosen. Between the two sessions of the campaign it can change, and with it the kernel: it is written down in each one.
- **How its Cilium behaves,** which is the reason for the first session (Task 7).
- **What Azure's pods reserve.** It is taken from others' clusters.
- **If the second plan is empty.** Azure fills in what one doesn't say, and the provider sometimes takes it for a change.
- **What it costs.** The prices are public, and the bill comes a day later.

## Where it fails without a word

| What happens | What is seen | What there is against it |
|---|---|---|
| The second factor is missing when entering | It can create, and not delete: the cluster stays, costing | It is looked at before creating anything |
| `destroy` ends well | It speaks of the state. What was made apart stays | The groups are asked what they have |
| What has to last is in the folder of the cluster | It goes with the first `destroy` | The list of what each folder creates |
| Two folders with the same state | Each one takes the other's things for leftovers | Each state has the name of its folder |
| Nothing is said of the updates of the system | Azure renews each machine every week, with the shop on it | It is off, and a test says so |
| Nothing is said of how many pods fit in a machine | 250, and a quarter of its memory kept for them | It is written |
| Nothing is said of the disk of the system | One apart, slower and paid for | The cache of the machine |
| A range of versions for the provider | The one that is in the file of fingerprints goes on being used, until somebody updates it | The version has to be a single one |
| A pod that doesn't fit | `Pending`, with Terraform, Helm and the rest of Argo CD saying that they have finished | What is reserved is added up |
| AKS changes by itself the programs that look at each pod, so that they leave its own alone | Argo CD undoes it, AKS does it again, and nobody says anything but that it isn't `Synced` | An annotation for the only one that matters. Imitated in kind: without it, undone within two seconds |
| The costs arrive 8 to 24 hours late | The warning comes when the session is over | It isn't a brake. What stops is the limit of the account |

## Thirty-three things broken on purpose

Over a copy, and five of them in a pull request that was closed. The eight that were asked for, each with its reason in the message: the pool without its taint, a machine of the B series, more than 6 CPUs, more than 4 of a family, a region that isn't offered, the updates on, the registry with the cluster, a provider that isn't fixed and a permission too many.

**Nine passed the first time,** and have a check now: the provider that isn't fixed (it looked at the file of fingerprints, which still had the good version), the state of a folder in that of another, another patch of Kubernetes than in kind, other addresses for the pods, the 250 pods by default, the drivers of disks on, the cluster that is paid for, GitHub trusted from a job without the environment, and the number of an account in a file.

**And what nobody notices:**

- **A disk that doesn't fit in the machine.** Only Azure knows it. The bootstrap asks for it, before any machine is created.
- **A number of `ci/capacity.toml` that has changed.** If Microsoft puts in one more pod, the sum will go on being right, and false.
- **A limit of the subscription that has changed,** for the same reason.
- **The second mistake of a folder.** When Terraform refuses something, it plans no further: the rest comes out once the first is fixed.

## Four lessons

1. **Where each thing is written decides when it dies.** It is the only thing that can't be mended afterwards.
2. **In Azure, what isn't said has a value,** and it is chosen for who wants to be up to date, not for who measures.
3. **«Complete» means that everything was asked for.** Whether it works has to be asked to somebody else.
4. **A test with a pretended Azure checks our memory, not Azure.** It is worth having, and it is worth knowing.

## Pending

- **The script of the checks of the first session,** rehearsed in kind: the next branch. [What it needs from this one](../../terraform/README.md#what-the-script-of-the-checks-needs).
- **The first session:** all of «what isn't known» above.
- **The pipeline that creates and destroys it** (Task 11), with the real plan, and where the identity of GitHub is tried for the first time.
