# Isolation (E3)

Whether the security of B and D isolates, in two parts. They are pods, not experiments of Chaos Mesh, but they run in the same way. The measurements and what they mean are in the [note](../docs/notas/isolation.md); how they go wrong without a word, in the [catalog](../docs/fault-catalog.md) (49 to 52).

| File | What it is |
|---|---|
| [`e3-intruder.yaml`](e3-intruder.yaml) | **The intruder (H2):** three pods that try to read the carts in `redis-cart`: with the proxy of Istio, without it, and a control that is allowed |
| [`e3-neighbor.yaml`](e3-neighbor.yaml) | **The noisy neighbor (H3):** a pod that takes all the CPU it can, for 2 min, on the node of a pod of `frontend` |
| [`e3.py`](e3.py) | Creates the pods of one of them, follows them, says whether the run is valid, and deletes them |

With the scenario up ([`argocd/README.md`](../argocd/README.md#a-scenario)), from the root of the repo:

```sh
FAULT=isolation/e3-intruder.yaml k6/run.sh boutique-b b-1    # without a load: ~80 s at most
FAULT=isolation/e3-neighbor.yaml k6/run.sh boutique-a a-1    # with the load and the witness, from minute 2 to 4
```

It leaves in `results/<run>/` what happened (`fault.json`) and, for the neighbor, what it cost (`slowdown.json`, from [`k6/slowdown.py`](../k6/slowdown.py)).

## When a run is valid

**The intruder.** The script puts a cart with a secret in Redis, and each pod asks for it five times: whoever says the secret has read the carts. A "no" only counts if:

- the control, on the same node, got in before and after each attempt;
- somebody says that they stopped it: Cilium counts the packets that a NetworkPolicy dropped, and the proxy of `redis-cart` the connections that it refused by identity.

Without that, a broken Redis would look like a scenario that is safe.

**The neighbor.** A neighbor that bothers no one would look like a scenario that protects everyone. So it has to:

- reserve what its file says, in every scenario;
- run on the node of a pod of `frontend`, which is the same at the end;
- have a thread for each CPU of the node, and use all of its limit (within 10 %) or, without one, at least a quarter of the node.

Whether it bothered anyone isn't a condition: that is the result.

If something isn't as it should be, the run ends with `NOT VALID` and the reason, and is repeated. The pods are deleted however it ends.
