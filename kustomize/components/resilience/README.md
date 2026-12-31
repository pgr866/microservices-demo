# The resilience factor

*[Español](README.es.md)*

Everything that sets C apart from A, and D apart from B. It puts **H4** to the test: with it, the user recovers sooner and fewer purchases fail.

| File | What it is |
|---|---|
| [`kustomization.yaml`](kustomization.yaml) | Joins the other four |
| [`stateless.yaml`](stateless.yaml) | Two replicas of the ten services that keep no state, spread over the nodes, and a pause of 5 s before stopping |
| [`startup.yaml`](startup.yaml) | A startup probe: it asks every second whether the service has started |
| [`pdb-shop.yaml`](pdb-shop.yaml) | A PodDisruptionBudget for each service |
| [`circuit-breaker.yaml`](circuit-breaker.yaml) | The circuit breaker of the catalog |

The commands below are for scenario D (`python3 argocd/scenario.py up boutique-d`); in C they are the same.

## Two replicas, spread

- **Two replicas of the ten *stateless* services** (they keep no data). **Redis stays at 1:** doubling it without replicating the data would split the carts.
- **`topologySpreadConstraints`** spreads them over the nodes, with at most `maxSkew: 1` more pod on a node than on the emptiest one:
  - **`topologyKey: kubernetes.io/hostname`:** they are spread by node, because kind has no zones.
  - **`matchLabelKeys`:** it only counts the pods of the same version. If not, the new ones would spread around the old ones and be left unbalanced once those go.
  - **`nodeTaintsPolicy: Honor`:** it doesn't count the nodes that a taint forbids, such as the control plane. If not, they would look like empty nodes and block the rollout.
- **Why not a mandatory anti-affinity** («never two on the same node»): with as many replicas as nodes, the extra pod of a rollout doesn't fit, and it gets stuck (fault 10).

```sh
kubectl get pods -n boutique-d -l app=frontend -o wide      # one on each node
```

## Stop without cutting

When a pod is deleted two things happen in parallel: it leaves its Service, and the kubelet stops it. The order is **`preStop`** (the pause of 5 s, only in C and D) → **SIGTERM** (it is asked to stop; the services finish what they have, in 10 s at most) → **SIGKILL** if the **grace period** runs out (30 s from the beginning, the pause included).

The pause is needed because, without it, the pod stops listening before the network finds out that it is gone, and there is a cut of ~1 s (fault 3).

## Start sooner: the startup probe

**It checks every 1 s until it succeeds once, and meanwhile the other two probes wait.** After 60 failures in a row, it restarts the container. It replaces the `initialDelaySeconds` of the base, which waited for a fixed time: `cartservice` is ready after 6 s instead of 31.

## Maintenance: the PDB

- **`cordon`** marks a node so that no new pods get in. **`drain`** does that and also evicts those it has, to empty it before maintenance.
- **PodDisruptionBudget (PDB):** guarantees a minimum of ready pods per service (`minAvailable: 1`), so `drain` takes them out one by one. **It only counts in voluntary evictions,** never in a direct deletion nor in the pod-kill of E2.
- **`unhealthyPodEvictionPolicy: AlwaysAllow`:** lets the pods that are already broken be taken out, so that `drain` doesn't get stuck.
- **There is no PDB with 1 replica** (Redis, A and B): it could never be met, and `drain` would wait forever (fault 9).

```sh
kubectl get pdb -n boutique-d                                                    # ALLOWED DISRUPTIONS: how many can be taken out now
kubectl drain boutique-worker4 --ignore-daemonsets --delete-emptydir-data        # empties it; the pods are created on the other node
kubectl uncordon boutique-worker4                                                # gives it back, always
```

The pods don't go back to their node by themselves. To leave it as it was, `scenario.py up` again.

## The circuit breaker

**For the gray failure:** a replica that fails those that call it, but answers the probes, so Kubernetes sees it healthy and does nothing.

- **Eject** (`outlierDetection`): after **5 errors in a row**, the proxy of the caller stops using that replica for **30 s** the first time, and for longer each time it relapses. **It never takes out more than half:** with two, one is always left.
- **Limit** (`connectionPool`): with more than 100 requests at once towards the catalog, it answers 503 at once instead of piling them up.
- **Only on the catalog,** which is where the faults are provoked (in production, on every service).
- **Each proxy has its own:** `frontend`, `checkoutservice` and `recommendationservice` count their errors separately.
- **Without `tls` in the rule:** with it, mTLS `STRICT` refuses every call, and without `STRICT` they would travel unencrypted (fault 23).
- It works because the proxy [gives up before `frontend`](../../../values/README.md#what-we-decided) and without retries.

**See it act.** In a terminal, the proxy of a `frontend`:

```sh
kubectl port-forward -n boutique-d deploy/frontend 15000:15000
```

In another, the gray failure (~9 min, and the fault comes in after 5):

```sh
FAULT=chaos/e2b-gray.yaml k6/run.sh boutique-d d-gray
```

And in a third one, during the fault:

```sh
curl -s localhost:15000/clusters | grep '3550||productcatalogservice' | grep health_flags      # one healthy, and the other /failed_outlier_check
kubectl get pods -n boutique-d -l app=productcatalogservice                                    # both 2/2 Running: Kubernetes sees nothing
```

In Grafana, the panel *Replicas ejected by the circuit breaker* of [Scenario](../../../observability/README.md#grafana).

## What happens with and without the factor

| Fault | With 1 replica (A, B) | With the factor (C, D) |
|---|---|---|
| **A pod dies** (E2) | The witness fails for 3-4 s, until there is another pod | It notices nothing, although the new pod takes a little longer to be ready |
| **Gray failure** (E2b) | 100 % of the purchases fail: there is only one replica, and it is the bad one | 8-16 %, until the circuit breaker ejects it |
| **A node hangs** | Kubernetes creates its pods on another after ~6 min (1 to give it up for lost and 5 of waiting) | The other replica goes on serving |

The numbers of the first two are from the [pilot in kind](../../../campaign/README.md#what-the-pilot-gave). How each thing was tested, in the [note](../../../docs/notes/resilience.md).
