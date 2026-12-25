# Resources and QoS

The second block of Task 4: requests and limits, QoS classes, CPU throttling, `OOMKilled`, quotas and noisy neighbors. Everything was done by hand with `kubectl` on the kind cluster, with one replica per service and no mesh, using the pods of [`kind/lab/`](https://github.com/pgr866/microservices-demo/tree/e6da8edb/kind/lab) and a background load ([`kind/load/`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#load-the-shop)). The faults provoked are in the [fault catalog](../fault-catalog.md) (5 to 8), with their commands and signals. This note keeps the model, the measurements side by side, and what they mean for the experiment.

## What it is

**Requests and limits.** Each container may request CPU and memory (`requests`) and have a ceiling for each (`limits`). Each part of Kubernetes reads a different one:

| Who | Reads | What for |
|---|---|---|
| Scheduler | Requests | A pod goes to a node only if its requests fit in what the node has left after the requests of its pods. Use and limits don't count |
| Kernel, CPU | Requests | The weight of the pod when CPU is short: the kubelet sets each cgroup's weight from them |
| Kernel, CPU | Limits | A share of each period of 100 ms; once it is spent, the container waits for the next period (throttling) |
| Kernel, memory | Limits | Over it, the container is killed (`OOMKilled`). There is no swap for pods (`memory.swap.max` is 0) |
| Kubelet | Requests | Who is evicted first when the node runs low on memory |

**QoS classes.** From the requests and limits of its containers, each pod gets a class (`status.qosClass`), and the kubelet gives its processes an `oom_score_adj`, which tells the kernel whom to kill first if memory runs out:

| Class | When | `oom_score_adj` |
|---|---|---|
| Guaranteed | Requests equal to limits, for CPU and memory, in every container. A limit alone sets the request to the same value | -997 |
| Burstable | Some request or limit, but not Guaranteed. The eleven pods of the shop | 2-999, lower the more memory requested: 993 for 100Mi on these nodes |
| BestEffort | No requests or limits at all | 1000 |

**When a node runs low on memory**, the kubelet acts if the memory available falls below its eviction threshold: it marks the node `MemoryPressure`, admits no new BestEffort pods, and evicts pods one at a time. The class isn't the order: first go the pods that use more memory than they requested, the one most over first (by priority before that), and last the ones within their requests, Guaranteed among them. Measured: a Burstable pod using 402 MiB with a request of 100Mi went before a BestEffort using 202 MiB, and the Guaranteed pod that had filled the node stayed. If memory runs out before the kubelet acts, the kernel kills by `oom_score_adj`, and there BestEffort goes first.

**What kind changes.** Each node reports the whole machine as its own (8 CPU and 13.6 GiB here, four times over), and kind sets no memory threshold for the kubelet to evict pods: as the kubelet sees it, a node never runs low. To see an eviction, the threshold of one node was raised for a while ([`kind/README.md`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#lab-pods)). The four nodes share the CPU of the machine, so a pod on one node competes with the pods of all of them.

## How it fails

What the user (the `watch` pod) saw, with 20 or 50 page loads a second in the background:

| Event | The user saw | Why |
|---|---|---|
| `frontend` at its CPU limit of 200m, at 50 page loads a second | p95 from 12 to ~80 ms; the median the same | Throttled in 92 % of the periods: it needed 247m |
| `cartservice` limited to 20m | Median from 8 to ~90 ms | Throttled in 79 % of the periods |
| `cartservice` starting under load, with its 300m | First requests at 1.5 s, and its first liveness check fails | .NET compiles the code of each call while throttled in 64 % of the periods |
| `redis-cart` over its memory limit | 503 for 5.1 s, then 18.5 s at the second kill; carts back to the last snapshot | `OOMKilled`, restart in the same pod, longer waits each time |
| The same, with `--maxmemory 200mb` | Nothing | Redis evicts the oldest carts instead of growing |
| Rollout with an exact quota | Nothing, and the new version never comes | No room for the extra pod of the rollout |
| Pod deleted, with an exact quota and a `preStop` pause | 503 for 2.3-2.9 s instead of nothing | The replacement waits for the old pod to finish its pause |
| Noisy neighbor with no requests | Nothing, though it took the 8 CPU | It only gets the CPU the others leave |
| Noisy neighbor requesting 4 CPU | Median from 10 to ~65 ms, p95 from ~20 to ~120 ms | It weighs 40 times as much as `frontend` |
| The same, with a limit of 4 CPU | Median the same, p95 ~40 ms | It can't take more than 4 |

Four lessons come out of it:

1. **CPU waits, memory dies.** Over a CPU limit a container is slowed down, and the user notices first in the tail (p95), not the median; nothing shows in events or logs. Over a memory limit it is killed and restarted, and what it kept in memory, or saved too long ago, is gone.
2. **The average hides throttling.** A container is throttled well below its limit if its work comes in bursts (12 % of the periods at half the limit), and a cold start is all burst: the liveness check of `cartservice` fails at every start with 300m, while steady throttling, even at 79 %, never failed a probe.
3. **Requests protect, not only limits.** The scheduler only reserves what is requested, and the kernel shares the CPU in short supply by requests: a neighbor without them can't hurt a pod with them, limit or not. A pod without requests is the one that loses.
4. **Quotas and limits change recovery.** An exact quota stops rollouts and makes a replacement wait for the old pod; a tight CPU limit slows down every start. Both come from the hardening and act on what resilience measures.

## How it is measured

- **What the user sees:** the `watch` pod, now with a line of latency (p50, p95, slowest) every 10 s, and the `load` pod for a constant rate of page loads in the background.
- **CPU and memory of each container:** the kubelet's cAdvisor metrics (`.../proxy/metrics/cadvisor`): CPU used, periods and throttled periods, memory working set. Two readings a minute apart give the rate. Memory available per node and pod: `.../proxy/stats/summary`.
- **What the scheduler sees:** `kubectl describe node` (`Allocated resources`, requests and limits per pod and in total).
- **What was refused:** the events of the pod (`FailedScheduling`), of the ReplicaSet (`FailedCreate` for quota), or the answer of `kubectl apply` (`LimitRange`); `Evicted` events and the `DisruptionTarget` condition for an eviction; `Last State`, `Reason` and `Exit Code` in `kubectl describe pod` for `OOMKilled`.
- **On the node:** the cgroup of each container (`cpu.max`, `cpu.weight`, `memory.max`, `memory.events`), the kernel log (`dmesg`) for the kills, and `crictl inspect` for the `oom_score_adj` the kubelet asked for.
- **Changing CPU without a restart:** `kubectl patch pod ... --subresource resize`. The pod then no longer matches its Deployment: a new pod comes with the old values.

## What it means for the experiment

- **The limits of B and D are to be sized from measured use.** Those of the manifests, Google's, already throttle `frontend` at 50 page loads a second; at the rate of the campaign, B and D would measure a wrong limit, not the cost of security (H1). They are sized in AKS, at the rate of the campaign, with room (AGENTS.md, Task 8).
- **H4b, the effect of security on recovery, has two measured causes:** with its CPU limit, `cartservice` starts slower and serves its first requests at 1.5 s; and an exact quota makes a replacement wait for the old pod, `preStop` pause included (6.3 s to ready instead of 1.2 s). The quota of B and D needs room for one more pod per Deployment.
- **The neighbor of E3 needs CPU requests in all four scenarios.** Without them it hurts no one here, limits or not, and H3 would hold for the wrong reason. A `LimitRange` whose default limit is below that request rejects it. Decided in Task 12 ([isolation.md](isolation.md), [ADR 0009](../adr/0009-the-noisy-neighbor.md)): it reserves 200m. In the scenarios, with the mesh and no requests in A, one without them does hurt, though less.
- **Memory pressure ranks by use over requests.** In A and C only the sidecar requests memory, so their pods are the likelier to be over their requests, and evicted first. kind can't show it without changing the kubelet; AKS sets its own thresholds, to check in the first Azure session.
- **Task 8:** `redis-cart` with `--save ""` and `--maxmemory 200mb` with `volatile-lru`, measured; the JVM of `adservice` stays as it is (heap of 6-8 MiB out of 126 MiB).
- **kind isn't the place to measure contention.** Its nodes share the CPU of the machine and have no memory threshold: the noisy neighbor and memory pressure measured here show the mechanism, and the numbers come from AKS, with separate node pools.
