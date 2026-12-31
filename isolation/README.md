# Isolation (E3)

*[Español](README.es.md)*

Whether the security of B and D isolates, in two parts: an **intruder** that tries to read the carts (H2) and a **noisy neighbor** that takes the CPU of its node (H3). They are pods, not experiments of Chaos Mesh, but they run in the same way.

| File | What it is |
|---|---|
| [`e3-intruder.yaml`](e3-intruder.yaml) | **The intruder:** three pods that try to read the carts in `redis-cart`: with the proxy of Istio, without it, and a control that does have permission |
| [`e3-neighbor.yaml`](e3-neighbor.yaml) | **The noisy neighbor:** a pod that takes all the CPU it can, for 2 min, on the node of a pod of `frontend` |
| [`e3.py`](e3.py) | Creates the pods of one of the two, writes down what they got and deletes them |

## The intruder

**Lateral movement:** getting into a compromised pod and jumping from it to other services. Redis has no password: in A and C, any pod reads the carts.

| Pod | What it is like | What it tests |
|---|---|---|
| `intruder` | With a proxy and the ServiceAccount `default`, as any new pod | The NetworkPolicy and the AuthorizationPolicy. `STRICT` lets it through, because its proxy already encrypts |
| `intruder-plain` | Without a proxy: it talks without encryption and has no identity | Also, mTLS `STRICT` |
| `impostor` | **The control:** it passes itself off as `cartservice`, with its label and its ServiceAccount, and always has to get in | That Redis answers |

- **All three comply with Pod Security and Kyverno,** so that only the network can stop them. An intruder refused when it is created would prove nothing about lateral movement.
- **The control is needed** because, with Redis down, the intruder gets the same error as when the security stops it (fault 49).

## The noisy neighbor

- **How the kernel shares out the CPU:** each pod uses as much as it wants while there is some to spare. When it runs short, it is shared according to what each one reserved. The limit always applies.
- **It is a pod with `stress-ng`,** with one thread per CPU, on the node of a `frontend`, which every page goes through.
- **It reserves 200m and says no limit.** In A and C it has none; in B and D the `LimitRange` sets it, 200m. **It is the only thing that changes** ([ADR 0009](../docs/adr/0009-the-noisy-neighbor.md)). It doesn't reserve more because it would be over that limit, and B and D would refuse it.
- **The number of H3:** how many times slower the slowest pages of the witness (p95) are with the neighbor than in the 2 min before, in the same run. 1 is that it didn't notice.

## Run them

With the scenario up ([`argocd/`](../argocd/README.md#a-scenario)), from the root of the repository:

```sh
FAULT=isolation/e3-intruder.yaml k6/run.sh boutique-d d-1    # without a load: ~80 s at most
FAULT=isolation/e3-neighbor.yaml k6/run.sh boutique-a a-1    # with the load and the witness, from minute 2 to 4
```

The intruder, in D, ends like this; in A and C it says `in 5 of 5 attempts`:

```text
intruder: read the carts in 0 of 5 attempts; stopped by the NetworkPolicy
intruder-plain: read the carts in 0 of 5 attempts; stopped by the NetworkPolicy
```

It leaves in `results/<run>/` what happened (`fault.json`) and, with the neighbor, what it cost (`slowdown.json`, from [`k6/slowdown.py`](../k6/slowdown.py)).

**See it while it happens:**

```sh
kubectl get pods -n boutique-a -l app.kubernetes.io/part-of=e3 -o wide --watch       # the pods of the test, and on which node
kubectl top pods -n boutique-a --containers | grep -E 'neighbor|frontend'            # the CPU that the neighbor takes
```

And in Grafana, the dashboard [Isolation (E3)](../observability/README.md#grafana).

## When a run is valid

**The intruder.** The script puts a cart with a secret in Redis, and each pod asks for it five times: whoever says the secret has read the carts. A «no» only counts if:

- the control, on the same node, got in before and after each attempt;
- Cilium says that a NetworkPolicy dropped packets meanwhile.

Without that, a broken Redis would look like a safe scenario.

**The neighbor.** A neighbor that bothers no one would look like a scenario that protects everyone. That is why it has to use at least 90 % of its limit or, without a limit, a quarter of the node. Whether it bothered anyone isn't a condition: that is the result.

If something isn't as it should be, the run ends with `NOT VALID` and the reason, and is repeated. The pods are deleted however it ends.

## What it gave in kind

| Scenario | Intruder: reads | Neighbor: times slower | `frontend`, waiting for a CPU |
|---|---|---|---|
| **A** | 40 of 40 | 5.6-8.5 | 27-31 % of the time |
| **B** | 0 of 40 | 1.00-1.05 | Less than 1 % |
| **C** | 40 of 40 | 3.9-5.6 | 14-16 % of the time |
| **D** | 0 of 40 | 1.00-1.04 | Less than 1 % |

- **The intruders of B and D were always stopped by the NetworkPolicy.** The impostor got in in all four: the real boundary is who can create pods ([RBAC](../kustomize/components/security/README.md#how-far-it-reaches)).
- **In AKS, the neighbor is worse.** In session 2, in A it brought the shop down: between 62 and 75 % of the pages of the witness failed, and there is no p95 to compare. It counts as worse than any other number (fault 75).

The measurements, in the [note](../docs/notes/isolation.md); how it goes wrong without a word, in the [catalog](../docs/fault-catalog.md) (49 to 52).
