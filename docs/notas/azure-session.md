# A session in Azure, prepared in kind and then done

The cluster of AKS will be on for an hour or two, at 0.40 € an hour, and what it has to answer is whether what was built in kind works there (Task 7). Here, what can be different in a Kubernetes that Microsoft runs though the version is the same, how to know that a network, a mesh and some metrics work and aren't just installed, what kind can rehearse of it and what it can't, how a session that costs money is prepared, and where a «everything is fine» hasn't looked at anything. The criteria, in [ADR 0019](../adr/0019-the-questions-of-a-session.md); how it is used, in [`azure/README.md`](../../azure/README.md); the whole session, in [`terraform/README.md`](../../terraform/README.md#a-session). **It was done on 5 December 2026:** [how it went, what AKS answered and where the rehearsals were wrong](#the-first-session). And then, [the plan that is checked and the net, in the repository](#the-plan-that-is-checked-and-the-net-in-the-repository), for the second.

## The same version isn't the same cluster

Kubernetes 1.36.4 is the same program in both. What is around it isn't, and it is what this experiment stands on:

- **The network.** AKS also brings Cilium 1.19, but another patch of it and with its own settings, which can't be changed. Three of them matter to Istio. If Cilium chose the pod itself, before the proxy of the mesh sees the call, some calls would skip the mesh ([below](#broken-on-purpose), what happens then); if it took out of each pod what isn't its own, no call would go through the proxy.
- **The head.** In kind it is a container that one can enter. In AKS it isn't seen at all, and it may be several copies behind one address. Each copy counts what it does, so whoever reads a counter twice may be reading two.
- **What is already in the machines.** Pods of Microsoft, which reserve CPU: 240m of the 1,900m of each machine of the shop. And the system of the machine, with its kernel, which is the newest there is that day. Chaos Mesh cuts the network of a pod with parts of the kernel that have to be there.
- **The names.** Prometheus finds the agent of Cilium by a label and by the name of a port; the policies let the shop ask the DNS by a label. Microsoft puts both. With another name there is no error: Prometheus reads nothing, and the shop finds nobody.
- **Who else writes.** AKS changes some objects by itself. Argo CD puts back what isn't as git says.

**Some of it can be read before going.** Microsoft publishes [how it tries its Cilium](https://github.com/Azure/azure-container-networking/tree/master/test/integration/manifests/cilium), with the manifests of each version. In those of 1.19 the label, the port and the three settings are as we need them. It isn't what our cluster will have, but it is the best sign there is for free. From there comes also something that no page said: a program that refuses the rules that others write in the firewall of the machine, which is what Istio and Chaos Mesh do. Read in its code, it only guards the network of the machine, and both write in that of each pod. And the DNS that AKS puts in each machine, which would leave the policies of B and D without names, [is off until Kubernetes 1.37](https://learn.microsoft.com/azure/aks/localdns-custom), and needs machines of 4 CPUs.

## Installed isn't working

Everything here can be installed, `Running` and green, and do nothing. So almost no question looks at whether something is there:

- **It is provoked, and then looked at.** The circuit breaker is asked by leaving a replica without an answer for 90 s: it has to be taken out, and the user has to go on buying.
- **It has a control,** something that has to come out the other way. The intruder doesn't get in, and another pod, the same but for its identity, does, before and after each attempt. Without it, a Redis that is down would look like a perfect security. The neighbor bothers nobody in D, and has to bother somebody in A.
- **Who says «no» has to say that it was them.** It isn't enough that the intruder stays out: there have to be packets that a NetworkPolicy dropped.
- **Two who count the same have to agree.** Of the pages of the user who watches, k6 counts 10.1 a second, and its proxy 10.2. They get to Prometheus by two ways. If one of the two were broken, they wouldn't.
- **It has to last.** Argo CD can say `Synced` at any moment in the middle of a fight that it has every ten seconds. What is asked is that in a quarter of an hour it hasn't had to write anything.

## What each question is worth in kind

| | What | What it is worth |
|---|---|---|
| **Rehearsed** | The DNS, the policies, the probes, the mesh, the circuit breaker, Chaos Mesh, the neighbor, the numbers of each hypothesis, Argo CD | The same code, on the same versions. What it says in AKS will be about AKS, and not about the script |
| **Imitated** | What Azure reserves, the sizes and the zones | On an AKS that isn't there, written from its documentation: the CI changed one thing each time, until 27 December 2026 ([ADR 0038](../adr/0038-the-tools-check-and-sign.md)), and the question had to notice. It says that it sees the difference, not that AKS is like that |
| | The download of the images, by their digest | From a registry on this computer, with Argo CD as if the cluster was the one of AKS. And from one that says no |
| | AKS changing what Argo CD keeps | A loop that changes the same object every ten seconds |
| | What is left at the end | An Azure that only remembers, and then the real account, only reading |
| **Only there** | How its Cilium behaves; whether the permission to download the images is enough; what its pods reserve; the kernel; whether the API server is one or several; how long it all takes | It is what the session is for |

## A session that costs money

**What is asked first is what would make the rest useless,** if it is quick. In two minutes it is known whether it is the cluster that was asked for, what its Cilium is like, whether there are names and how much room there is. Then, what takes long by itself, all at once: while Argo CD brings the tools, the machines download every image, so that nobody downloads anything later in the middle of a fault. And last, what has to be provoked.

**One scenario answers almost everything.** D has at once the policies, the quota, mTLS, two replicas and the circuit breaker, and it is what takes the most room. One run answers several questions: the replica without an answer says whether Chaos Mesh cuts the network of a single pod, whether the circuit breaker acts, whether the mesh shares out the calls and whether they are encrypted.

**The quarter of an hour of Argo CD goes by while the faults are provoked.** Nobody waits for it.

**When to stop is written before.** The worst that can happen isn't a «no», but an hour of looking at it with the cluster on. Each «no» says whether something has to be done again, and then the session is over: the plan B is prepared at home. Only what a push puts right is tried again, once.

**That nothing is left is asked of Azure,** once the cluster is gone. Terraform says «Destroy complete!» of what it remembers. The list of everything in the subscription is a copy, and may be late. So there are four questions: the groups and that list, each kind of what is paid for to who has it, how many CPUs and addresses are being counted, and, first of all, whether it is the right account: in another one there is nothing either, and everything would look perfect.

## The rehearsal

Twice, one after the other, on the night of 4 December 2026. Each one from a closed session, and asking as soon as it was opened, as it will be in Azure.

- **25 of 25 in 22 minutes and a half,** both times: two minutes of them waiting for Argo CD, and 18 provoking things.
- **The same answers.** Of the 280 facts written down with them, 11 were different, all of them measures: 14 and 18 of every 100 purchases failed with a replica without an answer, the neighbor made the slowest pages of A 4.6 and 4.3 times slower, and those of D, 1.04 and 1.02.
- **Nothing of it stayed in the cluster,** also when it was cut in the middle of a fault.

In AKS it will take some minutes more, since every image has to be downloaded: ~30. With creating and destroying, about an hour with the machines on, and ~0.60 €.

A rehearsal before those two had said no to one question, that of the counters of the API server. It had been started again twenty minutes before, to give back its memory, and the question took that for several of them. Now it knows the difference.

## Broken on purpose

One thing at a time in kind, each question asked alone, and then put back:

| What | Who says no, and why |
|---|---|
| The context of AKS points to kind | The first question: «the machines are of kind, and not of azure». Nothing else is asked |
| A pod that doesn't fit | `pending`, with what the scheduler says |
| D doesn't fit; then, the neighbor next to it | `shop`; `fits` |
| A tool that can't be read from git | `argocd`, after five minutes without anything changing |
| The port of Cilium with another name | `names`, with the ports that there are; and `sources`: Prometheus reads 0 agents of 5, «and it doesn't even look for the others» |
| The circuit breaker taken away | `breaker`: 88 of every 100 purchases failed, against 16 |
| No NetworkPolicies | `intruder`: it doesn't get in, since the mesh stops it, but no policy says so |
| The DNS down | `dns`; and what needs it isn't looked at |
| The agent of Chaos Mesh can't do its part | `cut`, with what the agent says |
| A metric that isn't kept | `sources` |
| The registry says no | `images`, with the reason of the registry, after five minutes of trying |
| Somebody changes an object every ten seconds | `steady`, with the name of the object |
| Something left in Azure | `left.py`, with what it is, what it costs and who should have taken it |

**And one that nobody had asked for: the Cilium that somebody else might have.** One setting changed, so that it chooses the pod before the proxy of the mesh sees the call.

- **In D everything was green and not one page was served.** The 21 pods ready, their probes passing, Argo CD `Synced` and `Healthy`, the 23 proxies read. But `frontend` listens on another port than its Service, and with the address changed the proxy of who calls it no longer knew the call: it let it go as it was, in plain text. D only takes what comes through the mesh.
- **In C, with the same Cilium, everything worked,** circuit breaker included, with 15 of every 100 purchases failed. C takes plain text, and the other services listen on the port of their Service, so the mesh still knew their calls. It shares them out by the name of who is called, not by its address.
- **So D is the one to ask.** Four questions say it: the setting, the pages, the calls that the mesh counted, and that of the circuit breaker, which says that it doesn't know.

**What it found wrong in the questions themselves:**

- **A false yes.** Prometheus goes on giving the last value of a metric for five minutes after it stops being kept. Asked right after a change, everything was fine. Now only what was read in the last minute counts, once Prometheus has what it has to read.
- **A «no» that would have taken the rest with it.** If the agent of Chaos Mesh can't put a fault on, it can't take it off either. The experiment stayed there, with a note that doesn't let it go, and so did its namespace. Every question after it would have been refused, with the cluster on. Now it is taken off by force, with the pods that it touched, also in the campaign.
- **To blame who hadn't done it,** twice. Without the circuit breaker, the answer was to prepare the plan B: now it looks first at whether the rule is there. And with that Cilium, 100 of every 100 purchases failed while a replica didn't answer, and it was put down to the circuit breaker. They were failing from before. This note was going to say so too, until the pages were looked at.
- **A yes that leaned on another one.** The probes only mean something if the policies are closing, and asked alone, nobody looked. Now it doesn't know unless a policy has stopped the intruder.
- **What an Azure that isn't there couldn't say.** The command that lists the disks wants to know the group, and the one that pretended to be it didn't. It was seen the first time that the real one was asked.

**What nobody notices:**

- **D without the policy that closes everything.** The others already close, on their way, all that matters here, and the intruder stays out all the same. The cluster can't tell; the CI does, which looks for it in B and D and nowhere else.
- **That the shop is closed, in the tests of its pages.** They pass just the same without a single policy. That is why they say only that it works.
- **A fight, while it lasts.** Argo CD said `Synced` and `Healthy` in the middle of it, and the question that only looks at that said yes.
- **What Microsoft changes tomorrow.** The answers are those of that day. The same questions are asked in each session of the campaign, and compared.

## Where a «yes» hasn't looked at anything

| What is said | What it may mean | What there is against it |
|---|---|---|
| The probes pass with everything closed | Nothing is closed | It is only asked once an intruder has been stopped by a policy |
| The limit protects from the neighbor | The neighbor bothers nobody | The same one, in A, has to be noticed |
| The intruder doesn't get in | Redis is down | The one that is allowed gets in, before and after |
| `Synced` | At this moment | A quarter of an hour without writing anything |
| A query has no errors | It is about something that nobody reads | How many places are read, against how many machines there are |
| A query has a value | It is the last one that there was | Only that of the last minute |
| Nothing is left | It is another account | What always lives there has to be there |
| `Destroy complete!` | Of what Terraform remembers | Azure is asked |
| Everything is fine | It was asked to kind | The cluster is named, and its machines say whose they are |

## The first session

On 5 December 2026, in the afternoon, from this computer: two hours were kept free, and the machines were on for 56 minutes. The answers are in [`aks-2026-12-05.json`](../../azure/answers/aks-2026-12-05.json), next to those of kind.

### How it went

| Phase | What happened | How long | Machines |
|---|---|---|---|
| GitHub | `infra.yaml`, approved by the author: 7 yes, and nothing on | 48 s from the approval | No |
| Enter | The code, in the browser, with the second factor. The pass says `mfa`, and so does one asked again for the state, which is what destroying would use | 2 min | No |
| Bootstrap | Nothing to create; the same limits as on the 4th | 1 min | No |
| The net | Tried for real with nothing to destroy: it went off at its minute, «destroyed» nothing in the three folders, and Azure said that nothing was left | 15 s | No |
| Registry and images | 1 to create; the ten images from the cache of this computer, and `session/1` | 2 min and a half | No |
| Cluster | 7 to create, after the author's yes to the summary of the plan | 7 min 15 s | From here |
| Argo CD | 5 to create; it brought the 17 applications 6 min later | 64 s | Yes |
| The questions | 25, by themselves | 34 min and a half | Yes |
| One try | The intruder, after a push to `session/1` | 4 min and a half | Yes |
| Destroy | 5, 7 and 1, each the same as what was created; then Azure: «Nothing is left» | 8 min | Until the cluster went |

**Nobody typed «yes».** Each plan was written to a file outside the repository, compared with [`ci/terraform.toml`](../../ci/terraform.toml) (to create) or with the state (to destroy), and that file, and no other, was applied. The file has the identifiers of the account: it was deleted at the end. The only yes was the author's, to the cluster, once the summary had been seen. Why, in [ADR 0021](../adr/0021-a-session-with-the-clock-on.md).

**A net, in case this computer lost who was running the session.** A timer of the computer's own system, outside of the session, would have destroyed Argo CD, the cluster and the registry two hours after the cluster began, and then asked Azure whether anything was left. Until then it kept the computer from going to sleep, and after a restart it would have gone off at the next login. It never had to act, and it was taken away at the end. If it had failed, the way out is the portal, from a phone: the cluster, *Delete*; then the registry.

**What it cost, by the hours:** 56 minutes of machines, ~0.37 €, and one day of registry, 0.15 €: about 0.52 € of the 0.60 that were planned. The bill arrives a day later.

### What AKS answered

**23 yes and 2 no, and none of them says that something has to be done again.** The plan B, the Istio of AKS, isn't needed.

- **The Cilium of Microsoft is another build, with the same five settings that matter.** Version `1.19.10-261107`, where kind has 1.19.11, and 92 of the settings of either side different or missing in the other (it gives the pods their addresses through a program of Azure, and leaves the masquerade to another). The five that Istio and the policies need are as in kind, and everything that depends on them works.
- **The mesh works on it:** 23 proxies, every call through them, encrypted, and shared out 3,108 to 3,136 between the two replicas of the catalog.
- **The circuit breaker:** with a replica cut off for 89 s and still ready for Kubernetes, 14 of every 100 purchases failed, and one replica was taken out. In kind, 8 to 18.
- **The policies:** the intruder didn't read the carts in 10 attempts, and a NetworkPolicy said so; who is allowed got in 11 times of 11. With everything closed, the probes still passed.
- **Chaos Mesh on the kernel of Microsoft** (Ubuntu 24.04, Linux 6.8) cut the network of a single pod and killed another.
- **The metrics:** Prometheus reads the agents of Cilium and the rest in each machine, and the two who count the pages of the user who watches say 10.0 each.
- **Argo CD,** a quarter of an hour without having to write anything.

The two «no»:

- **The head is two.** Two API servers answered, and their counter of the pods created went back 27 times in half an hour: each copy counts its own, and Prometheus reads whichever answers. The time that the admission of a pod takes (H4b) can't come from there: it comes now from Kyverno and istiod ([ADR 0022](../adr/0022-the-time-of-the-admission.md)), as [put right afterwards](#put-right-afterwards).
- **What Microsoft reserves isn't what the list says, said the question; and the question was wrong.** It said that Cilium reserves nothing, where the list says 100m. Cilium asks for its 100m in its container of start, which runs before the others and which the scheduler counts, and the question doesn't. `kubectl describe node` says 240m of Microsoft on each machine of the shop, and the list adds up to the same. Had the list been «put right» from that «no», the CI would have said that everything fits with 100m that aren't there. Two numbers of the memory were different, and they are now: [`ci/capacity.toml`](../../ci/capacity.toml).

And one that said no and was put right in the session: **the intruder didn't fit.** Its three pods go together, on one machine, and each takes the 100m that the LimitRange gives to whoever says nothing: 340m with their proxies. Next to D, the machines of the shop have 140 and 230m left (the question that looked at it said 240 and 330: it didn't count the 100m of Cilium either). In kind, with 8 CPUs, it never showed. With 10m each, written in [`e3-intruder.yaml`](../../isolation/e3-intruder.yaml), it fitted, and said yes. They only sleep and ask Redis.

### What Microsoft puts in the machines, and what can't be seen

- **In each machine:** the program that gives the pods their addresses, the one that hides them behind the address of the machine when they go out, the one that tells Azure what the machine is, and Cilium, with a guard of its rules of the firewall and a collector of its logs. 240m of CPU.
- **In the one without a taint:** the two copies of the DNS and what decides how many there have to be, the two agents through which the head reaches the machines, two of the metrics server, which a program of Azure resizes by the number of machines (314 to 319m that day), and the operator of Cilium. 834m in all.
- **What it puts back:** 41 objects carry a label with which AKS restores them if somebody changes them, 39 of them every time. Three webhooks of its own look at what arrives: two at the machines, and one at each pod that is created, ours too. And three groups of kinds of object that kind doesn't have, two of Azure's network and that of Cilium.
- **Next to the cluster,** in the group that it makes for itself: the two sets of machines, the balancer, its public address, a firewall of the network and the identity that downloads the images.
- **What can't be seen at all:** the head. There is no node of it, no pod and no log; only what it answers, and it answers from two places.
- **Both copies of the DNS were on the same machine,** the only one without a taint. If it fell, the shop would find nobody. It is known, and doesn't change a session.
- **The disk:** the images take 14 to 17 GB of the 51 of each machine, and the kubelet would start deleting them at 85 %.

### Where the rehearsals were right, and where they weren't

**Right, all that depends on our code:** the same 23 answers as in kind, with the same numbers where they can be compared. The five settings of Cilium had been read in the manifests that Microsoft publishes, and they were those. The CI adds up what is reserved, and said that next to D the machines of the shop would have 140 and 230m left: they had that, to the millicore, once the 100m of Cilium that the question didn't count are put back (it said 240 and 330).

**Wrong:**

- **Kind has 8 CPUs where AKS has 2,** and nothing that is reserved shows there. The CI counts D and the noisy neighbor, not the pods of the intruder, which say nothing and take what the LimitRange gives them.
- **A question that never had to count a container of start.** Kind has none of them. The Azure that isn't there had been written without one either.
- **The head of kind is one.** That was known, and the question was there for it.
- **Everything is slower:** Argo CD took 6 min where kind takes 2, D went up in 38 s where it takes 27, and the pod that replaces a killed one was ready in 10 s, not 5. The machines have two cores, and every image is downloaded.
- **The neighbor in A made the slowest pages 8.3 times slower,** where kind says 4.3: with two cores, it takes 1.57 of them. In D the pages were faster while it was on (0.85): the 30 s of warm-up of these runs again (fault 57), not the limit.

### What fails without a word

| What happens | What is seen | What there is against it |
|---|---|---|
| The command line of Azure gets its output option before the command | It doesn't know the command, and installs by itself an extension in preview that takes the place of the commands of AKS. Its error is another one | The option after the command; and, during a session, `az config set extension.use_dynamic_install=no` |
| A pod asks for its CPU in its container of start | The question says that it reserves nothing; the scheduler counts it | The question counts as the scheduler does: the containers, or the biggest container of start if it is more |
| The CI image is built with its own copy of `ci/capacity.toml` | A change in the list says nothing until the image is built again | `ci/run.sh`, which reads the list of the repository |
| The machines show less memory than their size | 7,937 MiB of 8 GiB, and 15,989 of 16. The CI counts the size: 300 to 450 MiB of room that isn't there | Harmless with 4.5 GB to spare; to be written down if memory becomes tight |
| `az aks get-credentials` | `kubectl` is left on the new cluster | `kubectl config use-context kind-boutique` right after it |
| `azure/left.py` writes its answer into the answers of the day, if they are there | Its test in the CI, without a name, would have written what an Azure that isn't there says into the real ones of that day. The repository is mounted read-only, and it failed instead | The test gives it a name of its own |
| `az acr login`, `kubelogin` | A pass of the registry stays in Docker's file, and the cluster and its user in that of `kubectl`, after `az logout` | `docker logout`, and `kubectl config delete-context`, `delete-user` and `delete-cluster` |

### What still isn't known

- **Whether the identity of GitHub can create and destroy.** This session was from this computer, with the author's account.
- **The bill.** The hours say 0.52 €; the portal, tomorrow.
- **Any number at the rate of the campaign.** These runs were at half of the rate of kind, on a shop whose limits aren't sized for these machines yet (Task 8).
- **Whether Microsoft changes something before the next session.** The same questions, and `check.py compare`.

## The plan that is checked and the net, in the repository

In the first session both were scripts of that day, outside the repository ([ADR 0021](../adr/0021-a-session-with-the-clock-on.md)). Before the second, which is half a day with the machines on, they are in `terraform/`: [`session.py`](../../terraform/session.py), the plan that is checked, and [`net.py`](../../terraform/net.py), the net. The steps of a session use them ([`terraform/README.md`](../../terraform/README.md#a-session)).

### Where they live

**On this computer, as on the first day,** decided by the author on 5 December 2026. The other way was GitHub Actions, the net or all of it, and what it gains is a net that doesn't depend on this computer. Against it:

- **The identity of GitHub has never created nor destroyed anything.** To find out in the second session that it lacks a permission, with the cluster half made, is what the net is there to avoid.
- **The author approves each run of its environment.** A net that goes off at a time would have to be a job approved at the start and asleep until then, six hours at most.
- **It can't delete the registry,** on purpose ([ADR 0020](../adr/0020-the-job-that-gets-into-azure.md)).
- **GitHub stopped running the workflows of this fork on the day of the first session, without a word.** A net that can be paused like that isn't one.

What is lost: the net needs this computer on and with the network; if not, the portal, and the limit of the account, as before. ADR 0021 doesn't change: it already said that the net is neither in Azure nor in GitHub. **Since 17 December 2026 the pipeline of the infrastructure creates and destroys** ([ADR 0031](../adr/0031-the-pipeline-that-creates-and-destroys.md)), with the comparison of `session.py`: in the second session it is GitHub that creates and destroys, and this computer is behind it, with the net armed and `session.py` for whatever GitHub can't do ([the steps](../../terraform/README.md#a-session)). A net in GitHub can come once its identity has created and destroyed something.

### The plan that is checked

- **To create,** what the plan makes has to be what [`ci/terraform.toml`](../../ci/terraform.toml) lists for its folder, by name, and nothing else is touched; what of that list is already there, it leaves. So a create cut halfway is repeated, and the budget, which is always there, says «nothing to change».
- **To destroy,** it has to delete what the state has, by name, and the state can't hold anything that its folder doesn't create: one with something of another folder is another state.
- **The second factor, before each step that creates or destroys,** in the pass and in a new one for the state. Without it, nothing is planned.
- **That file, and no other.** It is kept with its fingerprint, and applying looks that it is the same; Terraform itself refuses one whose state has changed since. It is deleted once applied or refused, from a folder that only the user of this computer can read and that a restart empties.
- **The author's yes, only to the cluster.** `create cluster` stops at the summary, which says also the version, the region, the zone and the machines, and `apply cluster` applies that plan. The rest applies by itself, if its plan is the one that was expected.
- **Only `-var` after the folder:** anything else, as `-target`, could plan less than the whole folder.

### The net

- **Three units of systemd,** the program that starts the services of this computer, those of its user: the timer, the net that it starts, and a lock that keeps the computer from going to sleep by itself until the net has run.
- **After a restart, at the login.** The timer remembers when it was armed, and if its time passed while it couldn't run, it goes off as soon as it can. A service of the user runs once the user is in.
- **It waits for Azure,** asking for a pass each minute for two hours: after a restart, the network may come later.
- **Each one before what it stands on:** Argo CD, 5 min at most, since the cluster takes it anyway; the cluster; the registry; three times each if they fail. Never the budget. Then [`left.py`](../../azure/left.py).
- **It destroys whatever the states have.** A net that refused, as `session.py` does, would leave the cluster on.
- **One command to arm it, one to look at it, one to take it away.** Armed again, it moves. `look` says when, whether the computer is kept awake and whether az still has a pass. `off` doesn't cut it while it destroys, and ends saying that nothing of it is left.

### How it was tried

- **In the CI, against a Terraform and an Azure that weren't there** (until 27 December 2026, [ADR 0038](../adr/0038-the-tools-check-and-sign.md)): a whole session, created and destroyed, and twelve things different, each with its «no» and its reason. A resource more, one less, another name, a state with something of another folder, a destroy that would leave one, something there that it would change, the second factor missing in either pass, nobody in Azure, a plan changed once checked and a yes without a plan; and a create cut halfway, which has to go on. And the net, as it was armed and in four situations: a cluster that fails twice, one that doesn't go, an Azure that doesn't let it in and a cluster that Terraform doesn't know of. With the order changed, or the registry left out, the check has to notice.
- **Eight things broken on purpose, in a copy:** the order of the net, the net without the registry, the list without it, a new folder with its state in Azure, the comparison letting one more through, not looking at the state, applying without the file and not asking for the second factor. The CI said no to each one, with its reason.
- **On this computer, the net as a rehearsal,** which only says what it would run: armed a minute ahead, it went off at its second and let the computer sleep again. A restart, imitated: armed, its timer stopped as if the computer were off, its time let pass, and started again: it went off within a second. Taken away, no unit, lock nor file was left. Armed for real with nobody in Azure, it says that at its time it couldn't destroy anything, and ends with an error.

### What fails without a word

| What happens | What is seen | What there is against it |
|---|---|---|
| The lid is closed | The lock is for what the computer decides alone. KDE takes the lid for itself (it holds its lock, in `systemd-inhibit --list`), and on this computer it never sleeps when idle: the lock of the first session protected from little | The steps say it: open, and plugged in. `look` says whether it is on its battery |
| az loses its pass during the session | The net goes off, and can't get in | `look` asks az: once in the middle of the session |
| The net is armed before entering Azure | It is there, and would destroy nothing | `arm` says it, and ends with an error |
| A new folder with its state in Azure | The net and `session.py` don't know it, and it is left on | The CI: each one is in what the net destroys or in what it never touches, and in `session.py` |
| Somebody changes the order of the net, or leaves a folder out | Argo CD without its cluster, or the registry on | Its order is on one line of [`net.py`](../../terraform/net.py) |

### What isn't known yet

- **That the net destroys for real.** Its test with nothing to destroy is the first thing of the second session, as in the first: `arm +1m`.
- **A real restart, and the lid.** The restart was imitated by stopping its timer; the lid is read in what KDE holds, not tried.
- **Whether the pass of az lasts half a day** without entering again. It depends on the rules of the university, and `look` says it.

## Five lessons

1. **Green is what there is, not what it does.** A shop with everything green didn't serve a page.
2. **A question that has never said no says nothing.** Half of the mistakes of this branch were in the questions, and only came out by breaking what they ask about.
3. **In what costs by the hour, what is decided on the spot is decided badly.** What each answer means is cheaper to write at home.
4. **«I don't know» has to be an answer.** Otherwise it ends up being a yes.
5. **A «no» can be wrong too.** The one that said that Microsoft reserves less was the question's mistake; put right from it, the CI would have promised room that isn't there.

## Put right afterwards

The same day, at home, what the session left that touches what is measured (faults 59 and 60 of the [catalog](../fault-catalog.md)):

- **The time of the admission (H4b) comes from Kyverno and istiod,** the same in kind and in AKS, and what the API server does inside only from kind ([ADR 0022](../adr/0022-the-time-of-the-admission.md); [observability.md](observability.md#the-time-of-the-admission-after-the-first-azure-session)). The rules of the API server say nothing where the one that answers changes, and `counters` asks the same: in AKS its «no» is only written down. `kill` asks whether Kyverno and istiod gave a time for the new pod: that is what the second session needs. (Since 23 December 2026 neither those rules nor `counters` exist: in AKS they would never say anything.)
- **`reserved` counts what the scheduler counts:** the containers and the sidecars, or the biggest container of start if that is more. The AKS that isn't there asks for Cilium's CPU in a container of start, and tries a list that says that it reserves nothing: with the old count the question said yes to it, and now it says no.
- **The CI counted each pod in the same way,** with what the LimitRange of its scenario gives to whoever says nothing, and adds up next to each scenario each part of E3 on its own: the neighbor next to `frontend`, or the three pods of the intruder together. With 100m each it fails, 2,010 of 1,900m next to D; with the 10m written, it passes, and leaves 160m in that machine.
- **The short plan in kind, again:** the same as before, and the new numbers in their place.

## Pending

- **The plan that is checked and the net:** done, in the repository and on this computer ([above](#the-plan-that-is-checked-and-the-net-in-the-repository)). Their test with nothing to destroy, at the start of the second session.
- **The pipeline that creates and destroys, with this computer behind:** written and tried against what isn't there ([the note](terraform.md#the-pipeline-that-creates-and-destroys)); for real, in the second session.
- **That the campaign names its cluster too.** Its scripts still use the one that `kubectl` is on.
