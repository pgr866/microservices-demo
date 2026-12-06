# Isolation (E3)

Whether the security factor isolates, in two parts (Task 12): an intruder, a pod that no rule allows, tries to read the carts in `redis-cart` (H2), and a noisy neighbor, a pod that takes all the CPU it is given, slows down the user or not (H3). They are pods, not experiments of Chaos Mesh, but they are launched, checked and taken away in the same way, with one command. The measurements and what they mean are in the [note](../docs/notas/isolation.md); how they go wrong without a word, in the [fault catalog](../docs/fault-catalog.md) (49 to 52); why the neighbor is as it is, in [ADR 0009](../docs/adr/0009-the-noisy-neighbor.md), and what counts of it, in [ADR 0010](../docs/adr/0010-cost-of-a-noisy-neighbor.md).

| File | What it holds |
|---|---|
| [`e3-intruder.yaml`](e3-intruder.yaml) | Three pods that try to read the carts: one with the Istio proxy, one without it, and a control, which is allowed |
| [`e3-neighbor.yaml`](e3-neighbor.yaml) | The noisy neighbor: stress-ng on every CPU of the node of a pod of `frontend`, for 2 min |
| [`e3.py`](e3.py) | Creates the pods of one of them, follows them, says whether the run is valid, and deletes them; `k6/run.sh` calls it |
| [`../k6/slowdown.py`](../k6/slowdown.py) | How many times slower the slowest pages of the witness were while the neighbor was on |

Neither file names a namespace: the pods are created in that of the scenario, and both are the same in the four. They meet Pod Security's restricted level and Kyverno's policies, so that nothing of the admission of B and D stops them; what their files don't say of CPU and memory, the `LimitRange` fills in there.

## The intruder

```sh
FAULT=isolation/e3-intruder.yaml k6/run.sh boutique-b b-1                # no load: ~30 s in A and C, ~80 s in B and D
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

## The neighbor

```sh
FAULT=isolation/e3-neighbor.yaml k6/run.sh boutique-a a-1      # the load, the witness and the neighbor from minute 2 to 4 of the measurement
python3 k6/slowdown.py results/a-1                             # what it cost, again
python3 k6/slowdown.py results/a-2 --start 2026-12-03T17:00:00Z --end 2026-12-03T17:02:00Z     # the same two stretches of a run without any
```

```text
neighbor: on boutique-worker3, reserves 0.2 CPU, with no limit
neighbor: from 2026-12-03T15:58:29.148Z to 2026-12-03T16:00:29.157Z, it used 6.07 of the 8 CPUs of its node
neighbor: on for 120.0 s, from 119.6 s into the measurement
  witness before    p95 35 ms, median 26 ms; 0 of 960 pages failed, in 120 s
  witness while on  p95 222 ms, median 121 ms; 0 of 959 pages failed, in 120 s
  witness after     p95 36 ms, median 25 ms; 0 of 443 pages failed, in 55 s
  the slowest pages took 6.34 times as long as before it, the median 4.65
```

**What it is.** It reserves 200m and says no limit. In A and C it has none, and takes whatever the rest of its node leaves it; in B and D the `LimitRange` gives it 200m, a fortieth of what it tries to use here.

**What makes a run count.** One that bothers no one leaves the numbers of a scenario that protects everyone. So a run is only valid if:

- the neighbor was admitted, and reserves what its file says (with 500m, B and D refuse it, and a run without a neighbor would look like a perfect limit, fault 51);
- it ran on the node of a pod of `frontend`, which was the same at the end and wasn't restarted;
- it got to its end with a thread for each CPU of its node, always busy, so that none was ever free for the others (with a single thread it used 1 CPU of 8, and the user noticed nothing, fault 50);
- it used what that gives it: its limit, within 10 %, or without one at least a quarter of the node. No more than a quarter, since the rest is what the others leave: in AKS the shop needs a good part of the 2 CPUs of each node.

Whether it bothered anyone isn't a condition: that is the result.

**When it was on** is what stress-ng says in its log, to the millisecond. It counts its own 2 min, so it ends without the script, and 5 min are the most the pod may last.

**In Prometheus and Grafana,** the dashboard *Isolation (E3)* has what the neighbor used and how often its limit stopped it, how long each container of the shop waited for a CPU (`namespace_pod_container:cpu_waiting_seconds:rate1m`), what the user noticed, and whether k6 and Prometheus had to wait too. All of it comes out in the CSV ([`observability/README.md`](../observability/README.md)).

**In kind,** the nodes are containers of one machine: the neighbor slows down the pods of every node, though most those of its own, and the desktop is one more neighbor. A video in the browser, ~2 CPU, took the slowest pages of C from 38 to 63 ms before the neighbor started. What kind says is whether the mechanism works; by how much, AKS. Before measuring, the desktop has to be quiet (`systemd-cgtop /`, the line of `user.slice`), and the memory looked at ([`kind/README.md`](../kind/README.md#argo-cd)).

## What both leave

Nothing. The pods are deleted however the script ends, also on Ctrl+C or a cancelled pipeline, and it checks that they are gone. If even the script is killed, they end by themselves, the intruder in 10 min and the neighbor in 2. The next run of E3 doesn't start while one is left, and no run at all starts with a pod in its scenario that isn't of the shop ([`argocd/scenario.py`](../argocd/scenario.py)).

In `results/<run>/`, `fault.json` has what was done, and `slowdown.json`, what the neighbor cost. `k6/run.sh` ends with 1, and prints `NOT VALID` with the reason, if a run isn't: it is repeated, never analyzed.

## By hand

```sh
kubectl create -n boutique-b -f isolation/e3-intruder.yaml
kubectl exec -n boutique-b intruder -c tools -- timeout 5 redis-cli -h redis-cart PING
kubectl delete -n boutique-b -f isolation/e3-intruder.yaml

python3 isolation/e3.py check boutique-b isolation/e3-neighbor.yaml                  # admitted, and with which limit
sed 's/cpu: 200m/cpu: 500m/' isolation/e3-neighbor.yaml > /tmp/neighbor-500m.yaml    # another one: its name must say neighbor
FAULT=/tmp/neighbor-500m.yaml k6/run.sh boutique-a a-3
```

Both images have to be on the nodes before a run, and both are the copies that the CD keeps and signs, which B and D ask for ([`ci/mirrors.toml`](../ci/mirrors.toml)): that of the intruder is that of `redis-cart`. `campaign/campaign.py` puts them on the nodes; by hand, the first time: `docker exec boutique-worker3 crictl pull <image of e3-neighbor.yaml>`, and the same on `boutique-worker4`.
