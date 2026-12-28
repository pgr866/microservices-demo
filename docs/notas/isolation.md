# Isolation: an intruder and a noisy neighbor

The third block of Task 12, and the last experiment of the campaign (E3): whether the security factor isolates. An intruder, already inside the cluster, tries to read the carts (H2), and a noisy neighbor takes all the CPU it can on a node of the shop (H3). Both by hand until now (faults 8, 13 and 16, and the [mesh with security](mesh-security.md)); here, within a run, with one command, checked as E2 and E2b are. Everything was done on the kind cluster on 2026-12-03, with the scenarios deployed by Argo CD, one at a time, at 20 page loads a second. The faults provoked are in the [fault catalog](../fault-catalog.md) (49 to 52); the decisions, in [ADR 0009](../adr/0009-the-noisy-neighbor.md) and [ADR 0010](../adr/0010-cost-of-a-noisy-neighbor.md); the commands, in [`isolation/README.md`](../../isolation/README.md). This note keeps the model, the measurements and what they mean for the experiment.

## What it is

**Lateral movement.** An attacker rarely gets in through what they are after. They take over something in front, with a flaw in it, and from there they go from one service to the next until they find the data. In Kubernetes, by default, nothing stops the second part: every pod may talk to every other, also of another namespace. `redis-cart` has no password, so in A and C any pod of the cluster reads the carts. The security factor of B and D puts three layers in the way, and the first one is enough: the NetworkPolicies, with which the node drops the packets of whoever isn't expected; mTLS `STRICT`, which refuses whoever has no certificate; and the `AuthorizationPolicy`, which looks at whose certificate it is.

**A noisy neighbor.** The pods of a node share its CPUs. While some are free, each pod uses what it wants, whatever it says in its file. When there aren't enough, the kernel gives each one its part, and there the two numbers of Kubernetes count, for different things:

- **What it reserves (request) is its weight.** The kubelet writes it in the cgroup of the pod, the group in which the kernel counts and limits what its processes use: 100m weighs 4, 200m weighs 8, and so on. In a busy node a pod that weighs 8 gets eight times the CPU of one that weighs 1. It takes nothing from anyone while there is some left.
- **What it may use at most (limit) is a ceiling,** with or without others waiting: 200m is 20 ms of each 100, and then to wait for the next period.

In A and C the services reserve nothing. Their pods weigh what the 20m of their proxy give them, 1, and any pod that reserves a bit more goes first.

**What a namespace says for a pod that says nothing.** A `LimitRange` fills in what each container leaves out (in B and D, 100m reserved and 200m at most) and refuses what goes over its maximum (1 CPU). A `ResourceQuota` adds up the whole namespace, and refuses the pod that doesn't fit. Neither of them slows anyone down: they decide once, as the pod is created, and what slows it down is the limit they leave written in it. So the same pair of objects limits one neighbor and refuses another, and the difference is in what it asks for: up to 200m, it gets in with a limit; over that, with no limit of its own, it would reserve more than it may use, and is refused (fault 51).

## How a "no" is checked

An intruder that doesn't get in proves nothing by itself (fault 49). In A, with the Service of Redis pointing nowhere and no security at all, it got `Connection reset by peer`: the words of B. So each "no" is asked two questions more, by [`isolation/e3.py`](../../isolation/e3.py):

- **Could anyone get in?** A control, the same image with the same command on the same node, with the identity of `cartservice`, tries before and after each attempt. If it doesn't get in, Redis or the way to it was broken.
- **Who said no?** The agent of Cilium counts the packets that a NetworkPolicy dropped, per node, and each "no" has to move it. (The validation below also asked the proxy of Redis how many connections it had refused by identity. In B and D the NetworkPolicy always gets there first, so since 28 December 2026 only Cilium is asked, [ADR 0041](../adr/0041-the-faults-in-two-short-scripts.md).)

And what counts as a yes isn't a port that answers, but saying a secret that the script has just put in Redis as one more cart: with a proxy, the port always answers, since it is its own proxy that does.

**Is it needed in Prometheus?** No. The counters of the proxies that say who connected to whom aren't kept there. In B and D they would show nothing, as the packets don't get to a proxy, and in A and C everybody gets in. The packets dropped were there already.

## The neighbor, designed by measuring

How much it reserves, how much it tries to use, where, and what limit it gets were decided with what each option did to the user ([ADR 0009](../adr/0009-the-noisy-neighbor.md) has all of them). The slowest pages (p95) of the witness, before the neighbor and while it was on, 1 min each:

| | Before | While it was on |
|---|---|---|
| A, reserving 200m, no limit | 37 ms | 326 ms |
| A, the same with a limit of 200m | 36 ms | 38 ms |
| B, reserving 200m, with the limit of its `LimitRange`, 200m | 43 ms | 46 ms |
| B, the same with no limit | 43 ms | 113 ms |

- **200m reserved, and no limit in its file.** It is the most that B and D let in without changing anything in them, it would fit in D on the nodes of AKS, and it weighs eight times as much as any pod of A.
- **Two things protect B.** Its services reserve their CPU, and with that alone the neighbor does less harm (113 ms instead of 326). The limit does the rest. The factor has both.
- **The limit alone would do,** too: in A, a neighbor with one of 200m bothers no one.

**The proof that it bothers is in who waits.** The kernel counts, for each container, the time in which it had something to run and no CPU to run it on. In A, `frontend` waited 31 % of the time while the neighbor was on, and 0.5 % before it. Using more CPU isn't the sign: a pod that waits uses no more than before. It is the one series that this block adds to Prometheus, one for each container.

## What it cost the user (decided, ADR 0010)

How slow the shop was already doesn't count, so each run is compared with itself: the slowest pages of the witness during the 2 min of the neighbor, divided by those of the 2 min before. 1 is a neighbor that no one noticed. Against another run it wouldn't be worth the same, since the pods land on other nodes each time; nor in milliseconds, which would mix in what B's own limits cost. And a page that failed counts as one that never came: an error at once would make the shop look faster.

## The validation in kind

The four scenarios, deployed from scratch by Argo CD for each round, one at a time, twice each in alternating order. Afterwards, a run with no neighbor in A and in B, and the neighbor once more in both.

**The intruder (H2).** Two pods, with the proxy and without it, five attempts each a round:

| | Read the carts | What stopped the others | The control |
|---|---|---|---|
| A | 20 of 20 | | 22 of 22 |
| C | 20 of 20 | | 22 of 22 |
| B | 0 of 20 | NetworkPolicy: cut after 1 s with the proxy, no answer in 5 s without it | 22 of 22 |
| D | 0 of 20 | The same | 22 of 22 |

With the load and the witness running, in B, the same, and the user lost no page.

**The neighbor (H3).** The slowest pages (p95) of the witness, over ~960 page loads each time:

| | Before | While it was on | Times slower | The neighbor used | `frontend` waited for a CPU |
|---|---|---|---|---|---|
| A | 38, 40, 35 ms | 248, 224, 296 ms | **6.5, 5.6, 8.5** | 5.8 of 8 CPUs | 27, 29, 28 % of the time |
| C | 38, 42 ms | 162, 164 ms | **4.3, 3.9** | 5.6 of 8 | 16, 14 % |
| B | 41, 41, 42 ms | 42, 43, 42 ms | **1.02, 1.05, 1.00** | 0.20, its limit | 0.8, 0.3, 0.4 % |
| D | 38, 40 ms | 38, 41 ms | **1.00, 1.02** | 0.20, its limit | 0.3, 0.2 % |
| No neighbor, A and B | 36, 38 ms | 36, 35 ms | 1.00, 0.92 | | |

- **H3 holds in kind, and not by little.** B and D with the neighbor are as far from 1 as a run without it. No page failed in any run, and the shop was back to what it was as soon as the neighbor was gone (36 to 41 ms, in every one).
- **A changes the most from one run to the next.** With one replica of each service, which of them share the node with the neighbor is decided anew with each deployment: `frontend` always, and four or five more. In the worst of the three, the catalog and the carts were there. `fault.json` has the list.
- **C suffers less than A,** probably because it has two replicas of `frontend` and the neighbor is next to one. In kind the other isn't out of its reach either, since the machine is one.
- **The limit worked all the time:** it stopped the neighbor in every period of 100 ms.
- **What measures wasn't slowed down.** k6 waited for a CPU 1.2 to 1.5 % of the time while the neighbor was on, 0.1 to 0.3 % before, and dropped no iteration; Prometheus, 1.1 to 1.5 %. On k6's own node, 2 to 3 %: it reserves its CPU (fault 52).

**The numbers agree.** The times slower from the file of the witness and from its histogram in Prometheus: 6.5 and 6.0, 5.6 and 5.4, 8.5 and 7.5 in A, 4.3 and 4.1, 3.9 and 4.0 in C, and within three hundredths in B and D. They aren't the same number, page by page in one and request by request in the other, with buckets ~9 % apart. Grafana and the CSV gave what Prometheus has, point by point. The packets dropped in B and D in Prometheus, 46 to 70 a run, are those of the attempts, 30 to 34 in the file, and the few that each new proxy loses as it starts.

**One of them didn't, and wasn't of this block.** The CPU of the neighbor was 0.20 in its file, and from 0.11 to 0.20 in Prometheus, Grafana and the CSV. The kubelet's readings arrive up to 23 s late, and the rule looked at the moment it was evaluated. Now it looks 30 s back, as that of k6 does 15 (fault 34). Checked with the last run of B and of A: 0.20 all along, and from 5.7 to 5.9 where the file says 5.82.

**After each run** the scenario was what git says, at the same commit, with nothing synced meanwhile and nothing of E3 left.

## How it fails

| Event | What happened | Why |
|---|---|---|
| Redis unreachable in A, with no security (fault 49) | The intruder got the same answer as in B, word for word | It is its own proxy that gives up, in both |
| A scan of ports from the intruder, in B (fault 49) | The port is open | The same proxy accepts every connection |
| A neighbor of one thread, in A (fault 50) | 1.05 times slower, as if A protected anyone | There was always a CPU free, and nothing to share out |
| A neighbor that reserves 500m, in B (fault 51) | Not let in: a run with no neighbor, the best result of all | The default limit, 200m, is less than it would reserve |
| A video in the browser of the machine (fault 52) | C 11.8 times slower, worse than A | The nodes of kind are one machine |
| The machine short of memory (fault 52) | Everything stopped for ~10 s | |
| Every Deployment of D restarted at once (fault 6) | The quota refused 10 pods for a moment | Each old pod counts during its pause |

Four lessons come out of it:

1. **A "no" is the easiest result to get by mistake.** Almost anything that breaks gives it, and gives it with the same words. It takes a "yes" next to it, from someone who differs in one thing only.
2. **The scarcity has to be there.** Requests and limits say nothing while there is CPU for everyone, and a test without scarcity finds that nobody needs protecting.
3. **To limit isn't to refuse.** Both are the same two objects, and both protect. Only one is what H3 is about, and from the results they can't be told apart.
4. **What is compared has to be the same but for one thing:** the same neighbor in the four, with only its limit changed; the same run before and during; the same pod, allowed and not.

## What it means for the experiment, and what kind doesn't say

- **E3 is ready to run:** one command for each part, the same files in the four scenarios, and a run that says whether it counts.
- **H2 is a yes or a no,** and what kind says of it holds: the same Cilium drops the same packets. In AKS it only has to be repeated on its managed one.
- **H3 is a size, and that of kind isn't worth anything.** It says that the mechanism is the one expected: the weight in A, the limit in B. By how much is for AKS, where each node has 2 CPUs of its own: fewer to compete for, a neighbor that only reaches its own node, and in C and D a second replica out of its reach. The other node of the shop isn't safe here, where the same neighbor took the pages from 36 to 130 ms.
- **The requests of B aren't those of the campaign yet** (Task 8), and they are part of what protects it.

## Pending

- **AKS:** the numbers, at the rate of the campaign; that the neighbor fits in D next to the system's pods of each node; and that `isolation/e3.py` can read there what the agent of Cilium counts, and Prometheus how long each container waits (Task 7).
- **The images** of both, from the registry of GitHub and signed (Task 10, also in AKS: [ADR 0027](../adr/0027-aks-reads-the-registry-of-github.md)).
- **The pilot** in kind, with every experiment of the campaign in a row (Task 12): done ([pilot.md](pilot.md)).
