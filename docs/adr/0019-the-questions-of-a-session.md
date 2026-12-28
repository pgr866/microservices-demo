# 0019. The questions of a session in Azure, and what a «no» decides, are written before asking

- Status: Accepted; without the pretended Azure in the CI since [0038](0038-the-tools-check-and-sign.md); the questions went once they were answered, since [0039](0039-azure-with-terraform-and-a-few-commands.md)
- Date: 2026-12-04

## Context

The first session in Azure exists to find out whether the mesh, the network and the metrics work on the Cilium that Microsoft runs, which is the only thing that could force work to be done again (AGENTS.md, section 2). The cluster costs 0.40 € an hour while somebody looks at it and thinks. What was pending was a list of things to check in three places of the documentation, and almost each of them had a script that already did it in kind.

Two things go wrong in a session like that. One is to decide on the spot: whether 30 % of the purchases failing is the circuit breaker working or not, or whether it is worth another hour. The other one is to believe a «yes»: a cluster where nothing is stopped by a NetworkPolicy also lets the probes through, and a neighbor that bothers nobody makes any limit look good.

## Decision

**One command asks 25 questions,** and each has three answers: yes, no and not looked at. The third one isn't a yes, and it is what a question that breaks or that has lost its sense gives.

**What a «no» means is written with the question, before asking it:** that something has to be done again, that it is put right from here, or that it is only written down. With each one, what to do.

**The limits between yes and no are fixed in the script, from what kind measured,** and are wide, since what is asked is whether the thing works, not how much:

| | Yes | In kind with it | In kind without it |
|---|---|---|---|
| The circuit breaker | It took out a replica, and fewer than 50 of every 100 purchases failed, in a shop that was working before | 8 to 18 | 81 to 88 |
| The limit of the neighbor | It is kept, and the slowest pages take less than 1.5 times as long | 1.0 | 3.9 to 8.5 |
| The calls shared out | Each replica of the catalog gets at least 40 % | 50 % | all or nothing |
| Argo CD | 15 min without having had to sync anything | | |

**Almost everything in scenario D.** It is the only one that has everything at once: the policies of the network, the quota, mTLS, two replicas and the circuit breaker; and the one that takes the most room. Then, only the neighbor, in A: without seeing it bother somebody, what D says of it is worth nothing.

**When to stop:**

- The cluster isn't the one that was asked for: nothing else is asked.
- Something has to be done again: that question once more, and if it says the same, destroy. The plan B (the Istio that AKS offers) is prepared at home.
- Something is put right from here: one try, if it is a push. Otherwise, from home.
- Everything is yes: destroy. There is nothing to look at with the cluster on.

**The cluster is named in the command,** and kubectl's current one is never used.

**Whether anything is left is another command, that only asks Azure.** Not Terraform, which only knows what it remembers; nor the cluster, which isn't there.

## Consequences

- The session is ~30 min of questions (22 and a half in kind), and about an hour with creating and destroying: ~0.60 €, half of what was planned.
- The load is half of that of kind: the limits of the shop aren't sized for these machines yet (Task 8). The numbers of the session aren't results.
- The same command, the same day of each session of the campaign, says whether the two clusters were the same.
- What kind can't have (what Azure reserves, its sizes, its zones) is tried on an AKS that isn't there, in the CI. That says that the question sees the difference, not that AKS is like that.
- A question that nobody has seen say «no» isn't finished.
