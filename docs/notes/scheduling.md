# Scheduling

The third block of Task 4: how the scheduler places a pod, node selectors and affinity, taints and tolerations, the spread of replicas, PodDisruptionBudgets and drains. Everything was done by hand with `kubectl` on the kind cluster, with the watch pod and no background load, using the pods and patches of [`kind/lab/`](https://github.com/pgr866/microservices-demo/tree/e6da8edb/kind/lab). The faults provoked are in the [fault catalog](../fault-catalog.md) (9 to 11), with their commands and signals. This note keeps the model, the measurements side by side, and what they mean for the experiment.

## What it is

**Filter and score.** The scheduler only chooses a node for each new pod; the kubelet of that node starts it. It first filters out the nodes where the pod can't go (a taint it doesn't tolerate, a label it requires, requests that don't fit), then scores the rest: each plugin gives each node 0 to 100 points, times its weight, and the highest sum wins. With one node left there are no scores. Measured for a pod of `productcatalogservice`: `evaluatedNodes=4 feasibleNodes=3` (the control plane filtered out by its taint), and `boutique-worker2` won by one point, 667 to 666, because it had the fewest requests. The scores are only in the scheduler's log at its highest verbosity ([`kind/README.md`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#the-schedulers-scores)). The scheduler places pods and never moves them.

**Labels and node affinity.** Nodes carry labels, some set by Kubernetes (`kubernetes.io/hostname`). `nodeSelector` sends a pod only to nodes with a label; `nodeAffinity` does the same as a requirement (`required...`, a filter) or a preference (`preferred...`, points). Both are *IgnoredDuringExecution*: checked when the pod is placed, never afterwards.

**Taints and tolerations.** A taint on a node keeps off the pods that don't tolerate it; a toleration in the pod lets it in, and nothing more. The effect of the taint says what happens to pods that don't tolerate it:

| Effect | New pods | Pods already on the node |
|---|---|---|
| `NoSchedule` | Not placed there | Stay |
| `PreferNoSchedule` | Placed elsewhere if they can | Stay |
| `NoExecute` | Not placed there | Evicted at once, or after the `tolerationSeconds` of their toleration |

Kubernetes taints nodes itself: the control plane (`NoSchedule`), a cordoned node (`node.kubernetes.io/unschedulable`), a node that stops answering (`node.kubernetes.io/unreachable` or `not-ready`, `NoExecute`). Every pod gets a toleration of 300 s for the last two, and a DaemonSet that must run on every node tolerates everything (`operator: Exists`, like the agent of Cilium).

**Node pools.** A pool of AKS is, for the scheduler, a label and a taint on each of its nodes. To send a pod to a tainted pool it takes both a toleration and node affinity: with the toleration alone, a stand-in for k6 had two possible nodes and landed in the `carga` pool by 4 points of resources, not by its toleration; with the affinity alone it stayed `Pending` ([`kind/lab/pools.yaml`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/lab/pools.yaml)). A pool without a taint is where everything else lands.

**Spreading replicas.** With no rule, the scheduler prefers to spread the replicas of a Deployment (100 points instead of 200 for the node that already has one), but it is a preference: the two CoreDNS replicas prefer different nodes and share one. Two rules make it strict:

- **Pod anti-affinity** (`requiredDuringScheduling...`, `topologyKey: kubernetes.io/hostname`): never two pods of the service on the same node. It binds both ways: the pods that have it keep any other pod of the service off their node.
- **`topologySpreadConstraints`**: at most `maxSkew` more pods on one node than on the emptiest; with `DoNotSchedule` the pod waits, with `ScheduleAnyway` it is a preference. By default it counts the pods of every version of the template, on every node the pod's node affinity allows, tainted ones included: `matchLabelKeys: [pod-template-hash]` counts only the pods of the same version, and `nodeTaintsPolicy: Honor` leaves out the nodes whose taints the pod doesn't tolerate.

**PodDisruptionBudget, cordon and drain.** `kubectl cordon` marks a node unschedulable; `kubectl drain` cordons it and evicts all its pods through the Eviction API, which refuses an eviction that would leave a service below its PDB (`minAvailable` or `maxUnavailable`), and retries every 5 s. Only evictions keep PDBs: a delete, a `NoExecute` taint, a node that fails or Chaos Mesh's kill don't.

## How it fails

What the user (the [`watch`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#watch-the-shop) pod) saw in each case, on `productcatalogservice`:

| Event | The user saw | Why |
|---|---|---|
| Rollout with required node affinity to a label no node has | Nothing, and the new version never comes | The new pod is `Pending`; the old one serves |
| The same, once the old pod was deleted | No catalog | The replacement is `Pending`; the Service has no endpoints |
| `NoExecute` taint on its node | 503 for 2.9 s | Its pods evicted at once |
| Its node hangs, with one replica | 504 for 7 min 39 s, until the node came back | Pod replaced after 54 s + 300 s; `frontend`'s connection stuck on the frozen pod |
| Rollout with required anti-affinity and as many replicas as nodes | Nothing, and the new version never comes | No node for the extra pod of the rollout |
| Rollout with topology spread and no `nodeTaintsPolicy` | Nothing, and the new version never comes | The control plane counts as a node with no pods |
| 20 pods stopped in rollouts and scale-downs with 2 to 4 replicas | Three cuts of ~1 s | `frontend` reconnected to a pod being stopped |
| Drain, one replica | 503 for 2.8 s | The same as a delete |
| Drain, one replica and a PDB | Nothing, and the drain never ends | No eviction allowed |
| Drain of the replica `frontend` uses, two replicas spread and a PDB | Nothing (2 of 4), 503 for ~1 s (2 of 4) | The reconnect hit the pod being stopped |
| The same, with a 5 s `preStop` pause | Nothing (3 of 3) | The old pod serves until it is out of the Service |
| Drain, two replicas on the same node | 503 for 2.9 s without a PDB, 1.0 s with it | Both at once, or one at a time |

Four lessons come out of it:

1. **The scheduler places, it doesn't move.** Rules are checked only when a pod is placed: a preference may not be met and nothing corrects it later, and a requirement that stops being met shows at the next move (a delete, a drain, a kill).
2. **A rule that can't be met stops rollouts without a sound,** like an exact quota (fault 6): anti-affinity with as many replicas as nodes, a spread without its options, a label no node has. The event gives one reason per node, the first filter it failed, so a second cause only shows once the first is fixed.
3. **A PDB protects against maintenance, not against failures.** It only stops evictions: over one replica it blocks the drain of its node forever, and over two on the same node it lets them go one at a time.
4. **Kubernetes takes minutes to give up on a node, and the user can wait longer.** A node that hangs costs 54 s + 300 s before its pods are replaced, and a gRPC connection to a frozen pod isn't broken by anything Kubernetes does. With one connection per service, what decides what the user sees is which replica `frontend` uses.

## How it is measured

- **What the user sees:** the `watch` pod.
- **Why a pod is `Pending`:** `FailedScheduling` events, with one reason per node; why a pod went where it did: the scores in the scheduler's log ([`kind/README.md`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#the-schedulers-scores)).
- **The nodes:** `kubectl get nodes` (`SchedulingDisabled`, `NotReady`, `Unknown`), `-L <label>`, and `-o jsonpath='{.spec.taints}'`; the tolerations of a pod in `{.spec.tolerations}`.
- **Evictions:** `TaintManagerEviction` events for a `NoExecute` taint; the retries of `kubectl drain`; `ALLOWED DISRUPTIONS` in `kubectl get pdb`.
- **Where a pod is:** `kubectl get pods -o wide`, and `sort | uniq -c` over the nodes to see the spread.
- **Which replica `frontend` uses:** the connections from its pod IP in the sockets of each replica, read on its node (`/proc/<pid>/net/tcp6`); `cilium-dbg service list` for the state of each backend of a Service (`active`, `terminating-not-serving`).
- **A node that hangs:** `docker pause` of its container ([`kind/README.md`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#freeze-a-node)).

## What it means for the experiment

- **The spread of the resilience factor:** `topologySpreadConstraints` by node, `maxSkew: 1`, `DoNotSchedule`, with `matchLabelKeys: [pod-template-hash]` and `nodeTaintsPolicy: Honor` ([`kind/lab/spread.yaml`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/lab/spread.yaml)). Without the first, rollouts end uneven; without the second, they stop in kind once each worker has a replica. Not required anti-affinity, which stops every rollout with as many replicas as nodes in the pool, nor a spread by zone, which kind doesn't have ([the design](../experiment.md#factors-a-22-design)).
- **The PDB goes only with two replicas,** in the resilience factor (C and D), never in the base or on `redis-cart`: over one replica it blocks drains forever. And a pod that isn't ready can always be evicted (`unhealthyPodEvictionPolicy: AlwaysAllow`, added later, when `kube-linter` asked for it): by default, with both replicas broken, neither could be, and the drain would wait for a service that was serving no one. It was checked against the API server without storing it, not in a drain. It doesn't act in E2, since a kill isn't an eviction: its effect shows in drains, which aren't part of the campaign.
- **The `preStop` pause also removes the ~1 s of a drain with two replicas,** besides those of rollouts and deletes (workloads block).
- **Without the mesh, `frontend` sends everything to one replica.** Which replica E2 kills decides whether the user sees anything; with the mesh in all four scenarios, Envoy balances each request, to check in the mesh block (fault 14).
- **A node that hangs is the clearest case for the circuit breaker,** though not part of the campaign: Kubernetes replaces the pods after ~6 min, and the stuck connection lasts until the node comes back. Whether the sidecar ends it is to be checked in the mesh block.
- **Node pools:** the pods that must run on `app` nodes need a toleration of their taint, DaemonSets included (Cilium has one; to check for Chaos Mesh's daemon, `istio-cni`, the pre-pull DaemonSet and the node exporter). How kind and AKS carry them is in [`platform.md`](../platform.md) (Tasks 4 and 7).
- **kind isn't the place to measure a drain's load.** Its nodes share the machine, so the pods of a drained node move to the same CPU; in AKS they move to the other `app` nodes, which need room for their requests.
