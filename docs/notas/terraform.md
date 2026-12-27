# Terraform and Azure, without creating anything

The infrastructure of the experiment, written, reviewed and tried as far as it can be without an account (Tasks 5 and 7), and then against the real one, [without spending its credit](#and-then-with-the-account). Here, how Terraform thinks, what a cluster of AKS is inside and who does what in it, how GitHub gets into Azure without a password and how an identity is tried, what can be known of an infrastructure before it exists and what can't, and where it fails without a word. Why it is so, in ADR [0017](../adr/0017-three-machines-in-aks.md), [0018](../adr/0018-terraform-by-what-lives-together.md) and [0020](../adr/0020-the-job-that-gets-into-azure.md); how it is used, with the steps of the first session, in [`terraform/README.md`](../../terraform/README.md).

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

**What is paid for,** with the prices of 4 December 2026 in Spain Central: the three machines, 0.376 € an hour; the balancer through which they go out to the internet, 0.023; and its public address, 0.005. In all, **0.40 € an hour**: ~0.60 € the first session, with its registry; ~2.50 the second one; ~8 the campaign of 20 hours. The registry, 4.60 € a month. Less than 20 € of the 83 that there are.

**Who may look inside isn't who may delete it.** The owner of the subscription creates and destroys a cluster, and by default can't list its pods: what is inside is another permission. Here it is given over the group that the cluster will be in, before it exists. Given with the cluster, it takes up to five minutes to count, and the first thing that Terraform does after creating it is to get in.

## How GitHub gets in without a password

A password kept in GitHub is a password that can be stolen, and that somebody has to change. Here none is kept. On 5 December 2026 a job of GitHub got into Azure for the first time, read and locked the state and planned the cluster, without creating anything ([the run](https://github.com/pgr866/microservices-demo/actions/runs/47459212097)). What happens, in order:

1. **The author asks for the job and approves it.** It is [`infra.yaml`](../../.github/workflows/infra.yaml), of the environment `azure`. An environment is a name that GitHub gives to a place where things are deployed, with rules of who may.
2. **The job asks GitHub for a paper** that says who it is, signed, worth 5 min. It can only if its workflow says `id-token: write`.
3. **The job gives the paper to Azure,** with the number of the identity that it wants to be. An identity is an account for a program: it has permissions and, this one, no password.
4. **Azure looks at the signature,** with the public keys that GitHub has on its site, and compares three things with what that identity believes: who signs, for whom the paper is, and who it says that it is. Letter by letter: `repo:pgr866@114260059/microservices-demo@1373478615:environment:azure`.
5. **Azure gives a pass,** which is what opens everything after that. It is worth **24 hours**.

It is a single request. Terraform makes it by itself, and the action `azure/login` for the command line of Azure.

Two things in «exactly that» would have gone wrong, and both were seen before trying:

- **The format changed in July 2026.** The repositories created since then sign with their number, and this one is of September. With the name alone, as most examples have it, Azure would say no. The bootstrap asks GitHub how it signs for this one.
- **«Only protected branches» lets in any branch here.** The option that GitHub has for that looks at an older way of protecting a branch; with the one that is used here, it finds none, and then everybody may. `main` goes by its name.

### What each barrier protects

**Azure only looks at the paper.** It knows nothing of branches, of approvals nor of who pushed the button: the paper says «environment azure», and the rules of that environment are of GitHub. They are two doors, with a different guard in each.

| Barrier | Who looks at it | Without it | Seen stopping |
|---|---|---|---|
| Permission to ask for the paper | GitHub | Any job of any workflow could ask for one | «GitHub gives none to this job» |
| The job is of the environment | Azure, in the paper | Any job of the repository would get in, also one of a branch that nobody has read | `401`, `AADSTS700213: No matching federated identity record found` |
| Only from `main` | GitHub | The same, naming the environment: who can push a branch can write in it any workflow | «Branch "lab/door" is not allowed to deploy to azure», before its first step and without asking the author |
| The author approves it | GitHub | Whatever gets into `main` gets into Azure | The run waits, with nobody else who can open |
| `main` only takes pull requests with the CI in green | GitHub | «Only from `main`» would mean «from wherever somebody pushes» | (Task 13) |
| The permissions | Azure, in each request | Once in, it could do what the owner can | Below |

The three numbers that the job needs (the subscription, the directory and the identity) are secrets of the environment, and they aren't a barrier: who has them has nothing without the paper. With them given to a job without the environment, on purpose, Azure said no all the same. They are secrets so that GitHub hides them in its logs.

### How an identity is tried

**What it can do, by doing it. What it can't, by reading it.** To see whether it can create a registry by creating one would end, the day that something is wrong, with a registry. Azure says what each one may do, and it was asked, in December 2026, by [a script](https://github.com/pgr866/microservices-demo/blob/e6da8edb/azure/infra.py) that isn't needed any more ([ADR 0039](../adr/0039-azure-with-terraform-and-a-few-commands.md)): its five permissions and no more, and nothing outside of its groups.

**It can't see all of itself.** An identity only sees where it has something. If one day it were given a permission in another group, it wouldn't say so: only the owner sees them all, and `terraform/bootstrap.sh` counts them at its end.

**Azure doesn't refuse a list:** it answers `200`, with only what who asks may see. An empty list doesn't mean that there is nothing. Two of the first three runs said no because the question expected a refusal.

### What escapes in a public log

The log of a job of a public repository is read by anybody. GitHub hides in it the exact value of each secret, and nothing else.

- **The plan** is 300 lines. The number of the subscription is in 3 and that of the directory in 1, and both are secrets of the environment: hidden. In its complete form, the one that programs read, there is also the number of who asks for it, which isn't: that form is never shown.
- **The errors are worse.** That of a permission that is missing says the number of the identity; that of a locked state, the name of somebody and of their computer.
- **A file that is uploaded isn't hidden at all.** Anybody with an account of GitHub can download it. So the plan isn't passed from one job to another: the one that creates makes its own.

### What has been tried, and what hasn't

| Seen, with the real ones | Not yet |
|---|---|
| GitHub signs, and Azure opens, also for the clusters | That a new cluster takes that pass, and how long it takes |
| The identity reads the state, locks it while it plans and leaves it free | That it writes what it has created |
| It plans the cluster, the same as the author | **That its permissions are enough to create it and to destroy it.** A plan only reads, and the first session was with the account of the author |

**One permission is wider than needed.** To create and destroy in its group it has a role that can delete the group as well, with three of its five permissions inside. Nothing would be lost: the bootstrap makes it again. A narrower role would have to be written by hand, with each action, and would break the first time that the provider asks for a new one.

## The pipeline that creates and destroys

[`infra.yaml`](../../.github/workflows/infra.yaml), by hand. The form says what to do, and what Argo CD deploys.

- **`plan`** says what would be created. The author reads it in its log, and only then approves the next one.
- **`create`** creates the cluster, gets into it, and installs Argo CD.
- **`destroy`,** the cluster, with one approval.

**Why two approvals to create.** With one, the author approves before the plan exists.

**How it gets into the cluster.** `azure/login` changes the paper of GitHub for a pass; `az` says where the cluster is, and gives another pass, for the application that every AKS with Entra ID believes. A permission over a cluster born a minute ago may take a while to count: it asks for up to 5 min.

**Argo CD goes with its cluster.** An application that is deleted stays until Argo CD has deleted what it deployed, and those that Argo CD wrote by itself outlive the one that holds them. To take it down in order there was a Job inside the cluster, which had its own way of failing ([fault 66](../fault-catalog.md#66-a-hook-that-fails-says-only-its-name)). Deleting the cluster takes all of it, and Terraform only finds out the next time: it looks for Argo CD, doesn't see it, and installs it. Tried on a small kind, deleted behind its back.

**The second factor** is asked of people: a policy of the university lets the author create without it, and refuses to delete. The identity has none, and in Microsoft's words «workload identities, such as managed identities and service principals, aren't impacted». A hypothesis until the second session. If it were wrong, the author destroys it from this computer.

**Until 27 December 2026 a script did all this,** with its own comparison of the plan ([how it was](https://github.com/pgr866/microservices-demo/blob/e6da8edb/docs/notas/terraform.md#the-pipeline-that-creates-and-destroys), and why it went, [ADR 0039](../adr/0039-azure-with-terraform-and-a-few-commands.md)). It never created anything.

## What can be known without creating anything

| What | With what | What it is worth |
|---|---|---|
| Each argument exists, and has a value that it takes | `terraform validate`, with the exact provider | It is the provider itself that says it. The first time it found a missing one |
| It says what was decided | `terraform test`, with an Azure that isn't there | That nobody undoes it without noticing: the taint, the zone, that nothing updates itself |
| What can't be had is refused | The same, asking for it | That the message comes before the plan, and not after ten minutes of creating |
| The bootstrap can run twice | The script itself, with an `az` that only remembered (until 27 December 2026, [ADR 0038](../adr/0038-the-tools-check-and-sign.md)) | That the second time it creates nothing, and that it gives those permissions and no others |
| It fits | What is reserved in the fullest machine of the shop, added up ([`ci/check.sh`](../../ci/check.sh)) | That no pod stays waiting. Checked against a real scheduler |
| Argo CD goes up and down | `kind` | All of it: it is the same module |

**An Azure that isn't there says yes to everything.** Those tests compare what is written with what we decided, and both were written by the same people. They say nothing of whether Azure would take it. What they are for is the day that somebody changes a line.

**Trivy or checkov.** Both look for known mistakes in Terraform, and neither was very useful. Trivy found five things and checkov twenty, all of them decided: without paid extras, with the door of the cluster on the internet because GitHub has to reach it. Then eight real mistakes were put in, one by one. Trivy noticed two, checkov four, and neither of them the cluster as the owner of everything, a public address on each machine, or the back door that runs commands. Those are in the tests now. Trivy stayed until 27 December 2026 ([ADR 0038](../adr/0038-the-tools-check-and-sign.md)): it had never found anything else. `tflint` stays out: what it adds is style, and it stopped with an error in one of our lines.

**Given an empty folder, `validate`, the tests and Trivy say that everything is fine.**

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
- **If the permissions are enough** to create and to destroy, above all those of the identity of GitHub, which so far has only read.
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
| What has to last is in the folder of the cluster | It goes with the first `destroy` | Whoever reads the plan |
| Two folders with the same state | Each one takes the other's things for leftovers | Each state has the name of its folder |
| Nothing is said of the updates of the system | Azure renews each machine every week, with the shop on it | It is off, and a test says so |
| Nothing is said of how many pods fit in a machine | 250, and a quarter of its memory kept for them | It is written |
| Nothing is said of the disk of the system | One apart, slower and paid for | The cache of the machine |
| A range of versions for the provider | The one that is in the file of fingerprints goes on being used, until somebody updates it | The version has to be a single one |
| A pod that doesn't fit | `Pending`, with Terraform, Helm and the rest of Argo CD saying that they have finished | What is reserved is added up |
| AKS changes by itself the programs that look at each pod, so that they leave its own alone | Argo CD undoes it, AKS does it again, and nobody says anything but that it isn't `Synced` | An annotation for the only one that matters. Imitated in kind: without it, undone within two seconds |
| Somebody takes the approval away from the environment, or lets in another branch | Nothing. Azure goes on opening: for it, the paper is the same | The bootstrap puts them back |
| A job names an environment that doesn't exist | GitHub creates it, without any rule. That is how the repository had `gke-staging`, inherited from Google and now deleted | Whoever reads the pull request |
| A secret that isn't there | It is empty, and the job goes on | Azure doesn't let it in |
| A job is cancelled while it plans | GitHub tells only the shell, and Terraform doesn't know. Killed, it leaves the state locked for whoever comes next | `exec`, so that Terraform takes the place of the shell. Tried with and without, over a Terraform that only locks: without it, locked; with it, free in a second |
| The trust in GitHub is taken away from the identity | It stops the new passes. One that is already out goes on being worth its 24 hours (by what it is; not tried) | Take its permissions away, not the trust |
| Azure is asked for a list that one may not see | `200`, and the list has less in it | What must not be seen is asked for one by one |
| GitHub stops running the workflows of a fork that runs many | The pull request waits for a check that doesn't begin, with everything operational in GitHub's own page of its state. It says so only in the page of Actions of the repository | It happened that day. Whoever maintains it turns them on again there |
| The costs arrive 8 to 24 hours late | The warning comes when the session is over | It isn't a brake. What stops is the limit of the account |

## Thirty-three things broken on purpose

Over a copy, and five of them in a pull request that was closed. The eight that were asked for, each with its reason in the message: the pool without its taint, a machine of the B series, more than 6 CPUs, more than 4 of a family, a region that isn't offered, the updates on, the registry with the cluster, a provider that isn't fixed and a permission too many.

**Nine passed the first time,** and had a check of their own until 27 December 2026 ([ADR 0038](../adr/0038-the-tools-check-and-sign.md)); those in the tests of Terraform, and the number of an account, still do: the provider that isn't fixed (it looked at the file of fingerprints, which still had the good version), the state of a folder in that of another, another patch of Kubernetes than in kind, other addresses for the pods, the 250 pods by default, the drivers of disks on, the cluster that is paid for, GitHub trusted from a job without the environment, and the number of an account in a file.

**And what nobody notices:**

- **A disk that doesn't fit in the machine.** Only Azure knows it. It was asked in December 2026: 50 GB, just enough.
- **What Azure reserves, if it has changed.** If Microsoft puts in one more pod, the sum of [`ci/check.sh`](../../ci/check.sh) will go on being right, and false.
- **A limit of the subscription that has changed,** for the same reason.
- **The second mistake of a folder.** When Terraform refuses something, it plans no further: the rest comes out once the first is fixed.

**And of what GitHub does in Azure,** thirty more over a copy, and the four that were asked for in two pull requests that were closed ([#42](https://github.com/pgr866/microservices-demo/pull/42), [#43](https://github.com/pgr866/microservices-demo/pull/43)). The CI noticed all that loosen something: the job without its environment, with more permissions, run by a push or each night, with somebody else's action, with the plan as a file, that applies. That check went on 27 December 2026 too: it was against mistakes, and it had only found those put there to try it. What stays:

- **The environment and Azure,** which only open to `main` with an approval. They are what stops whoever can push a branch, who runs there whatever they want.
- **The pull request, read before it is merged.** What each job may do is written next to it.
- **The account of GitHub of the author is above all of it.** It approves, changes the rules and can skip them.

## Five lessons

1. **Where each thing is written decides when it dies.** It is the only thing that can't be mended afterwards.
2. **In Azure, what isn't said has a value,** and it is chosen for who wants to be up to date, not for who measures.
3. **«Complete» means that everything was asked for.** Whether it works has to be asked to somebody else.
4. **A test with a pretended Azure checks our memory, not Azure.** It was worth having while the scripts were written, and it went later ([ADR 0038](../adr/0038-the-tools-check-and-sign.md)): the two times that the real one answered something else, ours had been written with the same mistake as the question.
5. **What can only be tried once it is merged is tried in pieces before.** Each refusal, in branches where it had to happen; the plan and the lock, with the author's session; and the questions, with everything that could be different. What was left for the real run was little, and that is where the two surprises were.

## Pending

- **The first session:** done on 5 December 2026, from this computer: there were machines in zone 1, the permissions of the author were enough, the system of the machines was Ubuntu 24.04 with Linux 6.8, and the second plan of the warning was empty. What it answered, in [its note](azure-session.md#the-first-session). Still not known: whether the identity of GitHub can create and destroy.
- **The identity of GitHub, tried for the first time:** done, [above](#how-github-gets-in-without-a-password).
- **The pipeline that creates and destroys it** (Task 11): for real, in the second session, with a net of this computer behind ([the steps](../../terraform/README.md#a-session)).
