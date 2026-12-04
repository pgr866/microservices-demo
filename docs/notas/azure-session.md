# A session in Azure, prepared in kind

The cluster of AKS will be on for an hour or two, at 0.40 € an hour, and what it has to answer is whether what was built in kind works there (Task 7). Here, what can be different in a Kubernetes that Microsoft runs though the version is the same, how to know that a network, a mesh and some metrics work and aren't just installed, what kind can rehearse of it and what it can't, how a session that costs money is prepared, and where a «everything is fine» hasn't looked at anything. The criteria, in [ADR 0019](../adr/0019-the-questions-of-a-session.md); how it is used, in [`azure/README.md`](../../azure/README.md); the whole session, in [`terraform/README.md`](../../terraform/README.md#the-first-session).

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
| **Imitated** | What Azure reserves, the sizes and the zones | On an AKS that isn't there, written from its documentation: the CI changes one thing each time, and the question has to notice. It says that it sees the difference, not that AKS is like that |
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

- **D without the policy that closes everything.** The others already close, on their way, all that matters here, and the intruder stays out all the same. The cluster can't tell; the CI does, since a file that nobody includes is an error there.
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

## Four lessons

1. **Green is what there is, not what it does.** A shop with everything green didn't serve a page.
2. **A question that has never said no says nothing.** Half of the mistakes of this branch were in the questions, and only came out by breaking what they ask about.
3. **In what costs by the hour, what is decided on the spot is decided badly.** What each answer means is cheaper to write at home.
4. **«I don't know» has to be an answer.** Otherwise it ends up being a yes.

## Pending

- **Whether GitHub gets into Azure,** also for free: the next branch (Task 11).
- **The first session,** with all of «only there». Its answers will go next to [those of kind](../../azure/answers).
- **That the campaign names its cluster too.** Its scripts still use the one that `kubectl` is on.
