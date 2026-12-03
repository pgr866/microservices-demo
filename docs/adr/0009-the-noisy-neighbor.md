# 0009. The noisy neighbor of E3: it reserves 200m, and only its limit changes between scenarios

- Status: Accepted
- Date: 2026-12-03

## Context

H3 says that the limits of the security factor protect the user from a noisy neighbor: a pod that takes all the CPU it can on a node of the shop. For it to be tested, the neighbor has to get in in the four scenarios, hurt in A and C, and differ in B and D only in the limit, which the `LimitRange` of those namespaces puts on it. That leaves to decide how much CPU it reserves (its request), how much it tries to use, next to whom it runs and what the `LimitRange` gives it.

What bounds the answer:

- **The kernel shares the CPU by what each pod reserves.** When there isn't enough for everyone, each pod gets its part in proportion to its request: it is its weight. The pods of A and C reserve only the 20m of their Istio proxy, and weigh 1; 100m weighs 4, 200m weighs 8.
- **The admission of B and D.** A container that says no limit gets the default one, 200m, and can't reserve more than that: 500m is refused (`must be less than or equal to cpu limit of 200m`, fault 51). With 4 CPU, as in the resources block (fault 8), H3 would measure the refusal.
- **The nodes of AKS.** A `D2s_v5` has 2 CPUs, ~1.9 to give out, and D reserves ~1.45 of them on each node, before the system's own pods. A neighbor that reserved 1 CPU wouldn't fit there in D, and would in A.

Measured in kind on 2026-12-03, at 20 page loads a second, 1 min each with a quiet minute in between. The slowest pages of the witness (p95), before the neighbor and while it was on:

| The neighbor, one thread per CPU of the node | p95, before → while on |
|---|---|
| A, reserving nothing | 36 → 102 ms |
| A, reserving 100m | 44 → 226 ms |
| **A, reserving 200m** | 37 → 326 ms |
| A, reserving 1 CPU | 37 ms → 2.7 s |
| A, reserving 4 CPU | One page in five failed |
| A, reserving 200m, with a limit of 200m | 36 → 38 ms |
| **B, reserving 200m: the `LimitRange` gives it a limit of 200m** | 43 → 46 ms |
| B, the same, with a limit of 1 CPU, the most that a container may have there | 39 → 51 ms |
| B, the same, with no limit (without its `LimitRange`) | 43 → 113 ms |

## Decision

[`isolation/e3-neighbor.yaml`](../../isolation/e3-neighbor.yaml), the same file in the four scenarios:

- **It reserves 200m** and 64 MiB, and says no limit. It is the most it may reserve in B and D, it fits in the nodes of AKS, and it weighs eight times as much as any pod of A and C.
- **It tries to use every CPU of its node** (`stress-ng --cpu 0`, one thread for each), whatever the node: with a single thread, the others stay free for the shop and no one notices (fault 50).
- **On the node of a pod of `frontend`**, which every page goes through and which uses the most CPU. In A and B it is the only one; in C and D, one of two.
- **For 2 min,** which it counts itself: it ends without the script that created it.
- **Without an Istio proxy:** it talks to no one.
- **The `LimitRange` and the quota don't change:** 200m reserved and 200m of limit by default is what they already said. The neighbor gets the limit and nothing else.

Rejected: a higher default limit, so that the neighbor could reserve more. It would make the hardening of B and D looser to fit the test, the neighbor wouldn't fit in D in AKS, and it isn't needed.

## Consequences

- **Two things protect B, and both are the security factor.** Its services reserve their CPU, which A's don't: that alone takes the neighbor from 326 to 113 ms. The limit takes the rest. H3 measures the factor as a whole; which part does what was measured here, once.
- **A neighbor that reserves nothing isn't harmless** in A and C, as it was when the shop had its requests and no mesh (fault 8): a page goes through more processes, each of which waits its turn on a busy CPU, and no pod of A has a weight to speak of.
- **In kind the node isn't a border for the CPU.** The nodes are containers of one machine, with the same weight each: the same neighbor on the other node of the shop, away from `frontend`, took the p95 from 36 to 130 ms. In AKS it wouldn't. So what is measured in kind is the mechanism, and by how much is for AKS, where there are also 2 CPUs a node to compete for, and not 8.
- **It doesn't slow down what measures it.** While it was on, k6 had to wait for a CPU between 1.2 and 1.8 % of the time (0.1 to 0.3 % without it) and Prometheus 1.2 %: about 2 ms of each request of the witness, of the ~290 that the neighbor added.
- The requests of B and D are sized again with the rate of the campaign (Task 8): if the default limit of the `LimitRange` changes, so may what the neighbor reserves. `e3.py` checks before each run that it is admitted as its file says.

How much slower the user was is the number of [0010](0010-cost-of-a-noisy-neighbor.md).
