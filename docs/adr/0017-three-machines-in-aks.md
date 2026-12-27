# 0017. Three machines in AKS: two for the shop, and one for everything else

- Status: Accepted; since [0038](0038-the-tools-check-and-sign.md) the CI adds up only the machines of the shop (`ci/check.sh`)
- Date: 2026-12-04

## Context

The plan was four machines of 2 CPUs in three pools: one for the tools (`sistema`), one for k6 (`carga`) and two for the shop (`app`). The subscription, Azure for Students, gives **6 CPUs in each region and 4 of each family of machines**, and neither can be raised without leaving the free credit, and with it the limit that stops everything when the credit is gone. Of the five regions that it allows, only Spain Central and Belgium Central offer it the machines that the experiment needs.

With 6 CPUs, three machines. The shop needs two that are the same: the scenarios with the resilience factor put a replica of each service on each. What is left is one for the tools and the load together.

What each thing reserves was never a problem in kind, where a node says that it has the 8 CPUs of the computer. A machine of 2 CPUs in AKS gives out 1,900m, and Azure puts its own pods in it:

| In the third machine | With what was reserved until now | Now |
|---|---|---|
| What Azure puts in | 834m | 834m |
| Argo CD, Prometheus and Grafana, Chaos Mesh | 275m | 275m |
| istiod and its agent | 600m | 110m |
| Kyverno, with the three replicas that it has in AKS | 400m | 100m |
| k6, its load and its witness, with their proxies | 1,290m | 390m |
| **Reserved, of 1,900m** | **3,399m** | **1,709m** |

Tried for real, in a kind with a node that offers what that machine would: with what was reserved until now, and without k6, Kyverno was left waiting for a place, and Terraform and Helm had said that everything was fine.

## Decision

**Two `D2ds_v4` for the shop and one `E2ds_v4`, with 16 GB, for the rest,** in Spain Central, with Belgium Central in reserve. The pool of the third one is `carga`, with its label and **no taint**: only k6 and the tests ask for a pool, and it is that one, and nothing asks for `sistema`. kind keeps its four workers.

**Each tool reserves what it used in kind and some more** (only in AKS; since 23 December 2026 in both clusters, in `values/`): istiod 100m (it used 78m at most), its agent 10m (9m), each replica of Kyverno 25m (24m).

**k6 reserves 250m for the load and 100m for the witness,** in kind too, instead of 1 CPU and 250m. The limits are the same as before. The most that the load ever used is 190m, at 220 page loads a second.

**The three machines in the same zone,** one of the buildings of the region. Between two buildings each call takes a little longer, and which pods are apart would change with each deployment.

**The system of each machine, in its own cache** (50 GB), and not in a disk apart: faster and not paid for. Not in the disk of 75 GB that these machines also have: in this generation, AKS only counts the cache, and asking for 75 would be refused when creating it.

## Consequences

- **The load and who measures share a machine.** A reservation only says who gets the CPU when there isn't enough, and in kind they used less than one CPU between them, so there should be. If there isn't, it shows: k6 drops iterations, which makes the run not valid, and Prometheus keeps how long each container waited for a CPU. The shop still has its machines for itself.
- **Scenario D with the noisy neighbor fits, with 30m to spare** in one of the two machines of the shop. With the agent of Istio as its chart has it, or with the drivers of disks that AKS puts in by default and nobody uses, it wouldn't. When the requests are sized for the rate of the campaign (Task 8), there are 30m for them, not more.
- **The CI adds it up** (`ci/checks.py capacity`), and it will say if something stops fitting. What Azure puts in is taken from others' clusters (`ci/capacity.toml`): the first session compares it.
- **Nothing that asks for one more machine works:** neither the autoscaler, whose demo stays in kind, nor updating a pool without stopping it. The cluster isn't updated: it is created again.
- **What was on two machines is on one.** The two replicas of the DNS, and the three of Kyverno: they cover for a pod that dies and not for the machine.
- The short plan of the campaign was run again in kind with the new reservations of k6 (`campaign/lab/short.toml`). The pilot wasn't: what it measured doesn't depend on them, because in kind k6 never ran out of CPU.
