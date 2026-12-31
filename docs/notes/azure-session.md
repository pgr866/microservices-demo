# A session in Azure, prepared in kind and then done

The cluster of AKS will be on for an hour or two, at 0.40 € an hour, and what it has to answer is whether what was built in kind works there (Task 7). Here, what can be different in a Kubernetes that Microsoft runs though the version is the same, how to know that a network, a mesh and some metrics work and aren't just installed, what kind can rehearse of it and what it can't, how a session that costs money is prepared, and where a «everything is fine» hasn't looked at anything. The criteria, in [ADR 0019](../adr/0019-the-questions-of-a-session.md); how it was used, in [the README of that time](https://github.com/pgr866/microservices-demo/blob/e6da8edb/azure/README.md), since the script that asked went on 27 December 2026 ([ADR 0039](../adr/0039-azure-with-terraform-and-a-few-commands.md)); the whole session, in [`terraform/README.md`](../../terraform/README.md#a-session). **It was done on 5 December 2026:** [how it went, what AKS answered and where the rehearsals were wrong](#the-first-session). **And the second one, on 29 December 2026,** with GitHub creating the cluster and at the rate of the campaign: [how it went](#the-second-session). And then, [the plan that is checked and the net, in the repository](#the-plan-that-is-checked-and-the-net-in-the-repository), for the second.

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

On 5 December 2026, in the afternoon, from this computer: two hours were kept free, and the machines were on for 56 minutes. [The answers, one by one](https://github.com/pgr866/microservices-demo/blob/e6da8edb/azure/answers/aks-2026-12-05.json).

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

**Nobody typed «yes».** Each plan was written to a file outside the repository, compared with a list (to create) or with the state (to destroy), and that file, and no other, was applied. The file has the identifiers of the account: it was deleted at the end. The only yes was the author's, to the cluster, once the summary had been seen. Why, in [ADR 0021](../adr/0021-a-session-with-the-clock-on.md).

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
- **What Microsoft reserves isn't what the list says, said the question; and the question was wrong.** It said that Cilium reserves nothing, where the list says 100m. Cilium asks for its 100m in its container of start, which runs before the others and which the scheduler counts, and the question doesn't. `kubectl describe node` says 240m of Microsoft on each machine of the shop, and the list adds up to the same. Had the list been «put right» from that «no», the CI would have said that everything fits with 100m that aren't there. Two numbers of the memory were different, and they are now: [`ci/capacity.toml`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/ci/capacity.toml).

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

- **Whether the identity of GitHub can create and destroy.** This session was from this computer, with the author's account. ([It can](#the-second-session).)
- **The bill.** The hours say 0.52 €; the portal, tomorrow.
- **Any number at the rate of the campaign.** These runs were at half of the rate of kind, on a shop whose limits aren't sized for these machines yet (Task 8).
- **Whether Microsoft changes something before the next session.** The short round of the second one says whether what is measured still works.

## The second session

On 29 December 2026. The machines were on for 4 h 11 min, ~1.70 €. It was to say whether GitHub can create and destroy, at what rate the campaign is measured and with which limits, and whether the CD and the round of GitHub work. All of it does, after putting right three things that kind couldn't show.

### How it went, the second time

| What | How it went | How long |
|---|---|---|
| Enter | The university refuses the code that was used the first time («You don't have access to this»). `az login`, with the browser, does | |
| The plan alone, from GitHub | 6 to add, for nothing | |
| Create, from GitHub | Two approvals | The cluster in 7 min 30 s; Argo CD at 10 min |
| The tools | Healthy at 24 min and not at ~13: [fault 73](../fault-catalog.md#73-a-webhook-that-azure-and-argo-cd-both-write-and-the-policies-that-never-arrive), and the controller of Argo CD without memory with 1 GiB (2 now) | 24 min |
| The calibration, in A | It holds 80 page loads a second, and not 90: the campaign goes at 48 ([ADR 0043](../adr/0043-the-rate-and-the-limits-of-the-campaign.md)) | 25 min |
| The new limits, in B and D | No container stopped in more than 1 % of its periods | |
| Production | Up, with its public address and a certificate of Let's Encrypt; 40 pages of 40. It followed `main` by itself 204 s after a merge | 65 s |
| The staging, from GitHub | 51 checks of 51, and deleted | 3 min |
| The noisy neighbor in D | Never got in: [fault 74](../fault-catalog.md#74-an-image-signed-too-many-times). Each image is signed only once now ([ADR 0044](../adr/0044-an-image-is-signed-once.md)) | |
| The short round, from GitHub | Six runs of seven valid. The neighbor in A wasn't, twice: [fault 75](../fault-catalog.md#75-a-shop-that-hangs-for-longer-than-its-own-deadline) | 68 min |
| The neighbor again, in C, A and D, from this computer | The three valid | 31 min |
| Destroy, from GitHub | One approval, 6 destroyed. Left in Azure: the storage of the state, the identity of GitHub and the `NetworkWatcher` | 6 min |

### What the round measured

One run of each says that it can be measured, not how much:

| | AKS | kind |
|---|---|---|
| E1 in D, p95 at 24, 48 and 72 | 42, 48 and 70 ms, no page failed | |
| E2 in D | The witness never noticed; the new pod was ready in 14 s; Kyverno took 4.3 s with it, as it hadn't seen its image | 0 s; 5 s; milliseconds |
| E2b, purchases that failed | 80 % in C′, 6 % in C | 81-88 %, 8-12 % |
| E3, the intruder | In A it got in 10 times of 10, and in B 0 of 10, stopped by the NetworkPolicy | The same |
| E3, the neighbor | In A, 62 to 75 of every 100 pages failed, and there is no p95; C, 22 times slower; D, 1.08. B wasn't measured | A 5.6-8.5 times, C 3.9-5.6, B and D 1.00-1.05 |

### What it leaves written

- **Azure reserves more than three weeks before:** 300m in each machine, and not 240. Its agent `azure-cns` went from 40 to 100m. With the old requests, D and the neighbor didn't fit. It may change again: it is the first thing to look at in the campaign.
- **The rest is as it was:** the same Kubernetes, Cilium and kernel version, and a newer image of the machines.
- **The memory of Prometheus:** 245 MiB of its 3 GiB after three hours and a half.
- **k6:** at most 0.12 of its one CPU and 439 MiB of its 1 GiB for the load, and 0.02 CPU and 91 MiB for the witness.
- **What went wrong was what kind can't show:** who else writes in an object, three copies of Kyverno that haven't seen an image, machines of two CPUs. That is what a session before the campaign is for.

### What still isn't known, after the second one

- **The bill,** which arrives the next day.
- **How much anything varies.** One run of each says nothing of it: that is what the five rounds are for.
- **Whether Azure changes something between the two sessions of the campaign.**

## The plan that is checked and the net, in the repository

After the first session, its two scripts of that day went into `terraform/`: one compared each plan with a list before applying it, and the other was a timer that destroyed everything if the session was lost. Since 27 December 2026 ([ADR 0039](../adr/0039-azure-with-terraform-and-a-few-commands.md)) the author reads the plan, and the net is one command ([the steps](../../terraform/README.md#a-session)). [How they were, and how they were tried](https://github.com/pgr866/microservices-demo/blob/e6da8edb/docs/notas/azure-session.md#the-plan-that-is-checked-and-the-net-in-the-repository).

What was learned with them, and is still true:

- **Closing the lid puts the computer to sleep,** and with it the net, whatever keeps it awake: KDE takes the lid for itself. Open, and plugged in.
- **A net armed before entering Azure is there, and would destroy nothing.** And if `az` loses its pass during the session, the same.
- **GitHub stopped running the workflows of this fork on the day of the first session, without a word.** A net there could be paused like that.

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

- **That the campaign names its cluster too.** Its scripts still use the one that `kubectl` is on.
