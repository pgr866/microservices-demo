# Isolation (E3)

Whether the security factor isolates: an intruder, a pod that no rule allows, tries to read the carts in `redis-cart` (H2). It is a pod, not an experiment of Chaos Mesh, but it is launched, checked and taken away in the same way, with one command (Task 12). The faults provoked are in the [fault catalog](../docs/fault-catalog.md).

| File | What it holds |
|---|---|
| [`e3-intruder.yaml`](e3-intruder.yaml) | Three pods that try to read the carts: one with the Istio proxy, one without it, and a control, which is allowed |
| [`e3.py`](e3.py) | Creates them, has each one try, says whether the run is valid, and deletes them; `k6/run.sh` calls it |

## The intruder

```sh
FAULT=isolation/e3-intruder.yaml k6/run.sh boutique-b b-1                # no load: ~30 s in A and C, ~1 min in B and D
FAULT=isolation/e3-intruder.yaml k6/run.sh boutique-b b-2 load witness   # the same at minute 2 of the measurement, with the load
```

```text
intruder: read the carts in 0 of 5 attempts; stopped by NetworkPolicy: Error: Connection reset by peer (1.01 s)
intruder-plain: read the carts in 0 of 5 attempts; stopped by NetworkPolicy: no answer in 5 s (5.0 s)
impostor: read the carts in 11 of 11 attempts
```

**What counts as getting in.** The script puts a cart with a secret in Redis, and each pod asks `redis-cart` for it: whoever says the secret has read the carts. Not whether the port answers: from a pod with the proxy, `nc -z redis-cart 6379` says it is open in B too, since it is its own proxy that answers.

**What makes a "no" count.** An intruder that isn't stopped by anyone, because Redis is down or its Service points nowhere, gets `Connection reset by peer`, word for word what it gets from a NetworkPolicy (fault 49). So a run is only valid if:

- the pods were admitted, and are the same from beginning to end: a pod refused at the admission proves nothing of the network;
- the control got in before and after each attempt. It is the same image, with the same command, on the same node; only its label and its ServiceAccount are others, those of `cartservice`. It is also the limit of the security factor, an impostor that no layer stops ([three intruders](../kind/README.md#three-intruders));
- each "no" has a layer that says it: packets that a NetworkPolicy dropped on the two nodes during that attempt, in the agent of Cilium, or a connection refused by identity in the proxy of `redis-cart` (`AuthorizationPolicy`). mTLS `STRICT` leaves no count in its proxy: an intruder that only it stops comes out as not valid. In B and D the NetworkPolicies come first, and if they didn't, it would be worth a look.

Two intruders by five attempts, in turns with the control. `results/<run>/fault.json` has each one: the answer, how long it took, the packets dropped, and who stopped it.

**In Prometheus,** nothing new: the packets dropped by a NetworkPolicy were already there, per node (`node_direction:cilium_drops_policy_denied:increase1m`). The counters of the proxies, who connected to Redis and as whom, aren't kept: in B and D the packets never get to a proxy, and where they do, the script asks the proxy of `redis-cart` directly.

## By hand

```sh
kubectl create -n boutique-b -f isolation/e3-intruder.yaml
kubectl exec -n boutique-b intruder -c tools -- timeout 5 redis-cli -h redis-cart PING
kubectl delete -n boutique-b -f isolation/e3-intruder.yaml
```

The pods name no namespace: each is created in that of its scenario. They end by themselves in 10 min, whatever happens to the script, and none may be left when another run starts.
