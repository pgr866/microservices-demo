# Fault catalog

Each fault is provoked on purpose in the kind cluster, diagnosed and written down: how it was caused, what the user saw, the signals that give it away, and how it was fixed. The catalog grows with each block of Task 4. Only two or three of these faults go into the measurement campaign; the rest are qualitative analysis for the thesis.

"The user" is the [`watch`](../kind/README.md#watch-the-shop) pod, which loads a product page ten times a second. Times are from the cluster of 2026-11-27 (faults 1 to 4) and 2026-11-28 (5 to 8): one replica per service, the manifests of [`kubernetes-manifests/`](../kubernetes-manifests/README.md). From fault 5 on, a background load of 20 or 50 page loads a second ([`kind/load/`](../kind/README.md#load-the-shop)) runs meanwhile, and the user's latency is the median (p50) and 95th percentile (p95) of its requests, every 10 s.

| # | Fault | Block | Status |
|---|---|---|---|
| 1 | [CrashLoopBackOff](#1-crashloopbackoff) | Workloads | Done |
| 2 | [Misconfigured probe](#2-misconfigured-probe) | Workloads | Done |
| 3 | [Forced pod kill](#3-forced-pod-kill) | Workloads | Done |
| 4 | [gRPC reconnect backoff](#4-grpc-reconnect-backoff) | Workloads | Done |
| 5 | [`OOMKilled`](#5-oomkilled) | Resources | Done |
| 6 | [`Pending` for resources or quota](#6-pending-for-resources-or-quota) | Resources | Done |
| 7 | [CPU throttling](#7-cpu-throttling) | Resources | Done |
| 8 | [Noisy neighbor](#8-noisy-neighbor) | Resources | Done |
| 9 | `drain` of a node, with and without PDB | Scheduling | |
| 10 | DNS failure | Network | |
| 11 | NetworkPolicy that blocks by mistake (mesh traffic too) | Network | |
| 12 | Unbalanced gRPC replicas without the mesh | Resilience | |
| 13 | Gray failure: a `Ready` replica that returns errors | Resilience | |

## 1. CrashLoopBackOff

**Provoked:** `frontend` without one of the addresses it needs, so it exits at start.

```sh
kubectl set env deployment/frontend -n boutique CHECKOUT_SERVICE_ADDR-
```

**What the user saw:** nothing. The change is a rollout, and with one replica the old pod stays until the new one is ready, which never happens. The rollout gets stuck, and `kubectl rollout status` fails once `progressDeadlineSeconds` (600 s) runs out. The shop goes down only if the old pod goes too (deleted, or its node lost) while the new version crashes.

**Signals:**

- `STATUS` `CrashLoopBackOff` and `RESTARTS` going up; `Last State: Terminated`, `Reason: Error`, `Exit Code: 1`.
- Between restarts the kubelet waits 10, 20, 40, 80 and 160 s, then 5 min each time (measured: restarts at 19:03:53, 19:04:04, 19:04:31, 19:05:26, 19:06:48 and 19:09:32, then `back-off 5m0s`). The wait resets once the container runs 10 min without failing.

**Diagnosis:** `describe` says what happens, and the logs of the container that died say why:

```sh
kubectl describe pod <pod> -n boutique             # Last State, Exit Code, BackOff events
kubectl logs <pod> -n boutique --previous          # environment variable "CHECKOUT_SERVICE_ADDR" not set
```

The exit code tells who stopped the container: 1 (or another small number) is the app failing; 143 is SIGTERM and 137 is SIGKILL, from the kubelet (a failed liveness probe, the end of the grace period) or, for 137, from the kernel (memory over the limit).

**Fix:** `kubectl rollout undo`, or `kubectl replace -f` with the manifest of the repo. The user saw nothing either: the old ReplicaSet already had its pod.

## 2. Misconfigured probe

A probe asks the container a question at an interval: the **readiness** probe decides whether it gets traffic, the **liveness** probe whether the kubelet restarts it, and the **startup** probe holds the other two until the app has started. The same mistake, a wrong port, does very different things depending on the probe:

| Provoked | What Kubernetes did | What the user saw |
|---|---|---|
| Liveness of `productcatalogservice` on port 3551 instead of 3550 | Rollout "successfully rolled out" in 1 s: readiness was fine. Then it killed the healthy container every ~30 s (3 failures × 10 s), and after 4 restarts went into `CrashLoopBackOff` | 503 for 1.0 to 2.8 s at each kill, then 68.4 s in a row with the 40 s back-off, and longer each time |
| Readiness of `productcatalogservice` on port 3551 | Pod `Running` but `0/1`, no restarts, `ready=false` in its EndpointSlice, rollout stuck | Nothing: the old pod kept serving |
| Liveness of `adservice` with no delay, every 2 s and restart at the first failure | The JVM needs ~7 s to listen and was killed at 2-3 s: 3 restarts in 20 s, then `CrashLoopBackOff` of an app with nothing wrong | Nothing here (the ad is optional and the old pod kept serving); on a service of the critical path, an outage |

```sh
kubectl patch deployment productcatalogservice -n boutique \
  -p '{"spec":{"template":{"spec":{"containers":[{"name":"server","livenessProbe":{"grpc":{"port":3551}}}]}}}}'
```

**The trap:** a successful rollout only means that the new pods got ready once. A wrong liveness probe shows up afterwards, as restarts.

**Signals:**

- Events `Liveness probe failed: timeout: failed to connect service "10.244.2.33:3551" within 1s` (the wrong port is in the message) and `Container server failed liveness probe, will be restarted`.
- The restart is in place: same pod, same IP, `RESTARTS` going up. Each one cost the user 1.0 or 2.6-2.8 s: `frontend`'s gRPC client tried to reconnect while the container was restarting, was refused, and waited 1 s, then 1.6 s more, before trying again (fault 4).
- For `adservice`, `logs --previous` is empty (killed before it wrote a line) and the exit code is 143: the kubelet stopped it, the app didn't fail.

**Fix:** the right port, and for a slow start a startup probe instead of a long `initialDelaySeconds`. With `startupProbe` (gRPC every 2 s, up to 30 failures, so 60 s to start) in front of the same aggressive liveness probe, `adservice` started with no restarts. It still took 25 s to get ready, though it listened at 7 s: its readiness probe waits 20 s before the first check and then checks every 15 s. Until a pod is marked ready it gets no traffic, even if it could already serve, and that adds to the recovery time when it replaces a pod that died (fault 3; probe review, Task 9).

**A right probe that is too tight: `cartservice`.** Nothing provoked: its probes use the default `timeoutSeconds: 1`, and the first health check after a start fails with `Liveness probe failed: timeout: health rpc did not complete within 1s`. The app listens 4 s after it starts, but .NET compiles the code of a call the first time it runs, and the CPU limit of 300m holds it back. It doesn't restart, since the liveness probe needs 3 failures in a row and the second one passes, but there is a single failure of margin. With a higher limit the failure goes away:

| CPU limit | First liveness check failed | CPU periods throttled in the first ~40 s |
|---|---|---|
| 300m (the manifest) | 6 of 6 starts | 41-64 % |
| 1 CPU | 0 of 3 starts | 7-10 % |

Even with 1 CPU the first check took 0.5 to 1 s. The kubelet's probe metrics give the time of each check (failed ones aren't in the histogram, only in the counter):

```sh
kubectl get --raw /api/v1/nodes/<node>/proxy/metrics/probes | grep 'pod="<pod>"'    # prober_probe_duration_seconds, prober_probe_total
kubectl get --raw /api/v1/nodes/<node>/proxy/metrics/cadvisor | grep 'pod="<pod>"' | grep cfs_   # throttled periods
```

In the experiment, only scenarios B and D set limits on the containers of the app, so only there would a cold start come this close to a restart. Under load, the same start also slows down the first requests of the user to 1.5 s (fault 7).

## 3. Forced pod kill

E2 will kill a pod the way Chaos Mesh does, deleting it with no grace period. Here it is next to a normal delete and a crash, on `productcatalogservice` (Go, one replica), and on `frontend`:

| How | What the app got | Recovery | The user saw |
|---|---|---|---|
| `kubectl delete pod` | SIGTERM: it drained and exited with 0 in under 0.5 s | New pod, ready in ~1 s | 503 for 2.6 s, 2.4 s |
| `kubectl delete pod --grace-period=0 --force` | SIGTERM as well, exit code 0 | New pod, ready in ~1 s | 503 for 2.7 s, 1.0 s |
| `kill -9` of the process, from the node | Nothing: exit code 137 | The same pod restarted its container in 0.6 s, same IP | 503 for 1.0 s |
| `kubectl delete pod` of `frontend` | SIGTERM | New pod, ready in 12 s (`initialDelaySeconds: 10` of its readiness probe) | No answer for 12.0 s, 11.3 s |

```sh
kubectl delete pod <pod> -n boutique --grace-period=0 --force
docker exec <node> crictl inspect -o go-template --template '{{.info.pid}}' <container-id>   # then: docker exec <node> kill -9 <pid>
```

**`--grace-period=0` is not a SIGKILL.** It removes the pod from the API at once, without waiting for the kubelet, so the ReplicaSet creates the new pod at once too. On the node, though, the kubelet still sends SIGTERM and gives the process a short grace period (2 s here) before SIGKILL. Our services drain in milliseconds, so for them it is the same as a normal delete. A crash the app doesn't see coming is a SIGKILL of the process (Chaos Mesh's `container-kill`), and Kubernetes recovers from it in another way: the same pod restarts its container, with no new pod and no new IP.

**The user waits longer than Kubernetes.** The new pod was ready in ~1 s, but the user got errors for 1.0 or 2.6 s: the steps of the reconnect backoff of `frontend`'s gRPC client (1 s, then 1.6 s more; fault 4). The two recovery times of the experiment, until the pod is ready and until the user is served, already differ here.

**The old pod closes too early.** On SIGTERM the app stops listening at once, while for a few milliseconds Cilium still sends it new connections, which are refused. That is why 4 of 5 rollouts cost the user 1.0 s of 503, though the new pod was already ready. A `preStop` pause keeps the old pod serving while it is taken out of the Service (`lifecycle.preStop.sleep.seconds: 5`, with 30 s of grace):

| With the pause | The user saw |
|---|---|
| Rollout | Nothing (2 of 2) |
| `kubectl delete pod`, with one replica | Nothing (2 of 2): the old pod served during the pause while the new one got ready |
| `--grace-period=0 --force` | One request failed after 1.2-1.7 s (2 of 2). The kubelet cut the pause after ~1 s, sent SIGTERM, and SIGKILL 2 s later (exit code 137): the app didn't finish draining in time |

The pause belongs to the resilience factor (C and D); a forced kill skips it, which is what E2 wants.

**`terminationGracePeriodSeconds`:** seven services had 5 s. The apps stop in milliseconds, so 5 s cut nothing here, but it left no room: the code waits up to 10 s for calls in flight, sized for the 30 s default, and a `preStop` pause counts within the grace period. The manifests now leave the 30 s default in the ten services. It is a limit, not a wait, so it delays nothing.

**Java exits with 143.** `adservice` ends with exit code 143 on every stop, also when its shutdown finishes cleanly: it is what the JVM returns after SIGTERM. While the old pod is removed, `kubectl get pods` shows it as `Error`, which is not a failure.

## 4. gRPC reconnect backoff

**Provoked:** `cartservice` scaled to 0 and, a while later, back to 1.

```sh
kubectl scale deployment/cartservice -n boutique --replicas=0
kubectl scale deployment/cartservice -n boutique --replicas=1
```

| `cartservice` gone for | Pod ready after scaling up | User served again, after the pod was ready | 503 in total |
|---|---|---|---|
| 26 s | 22 s | 18.8 s later | 66.9 s |
| 210 s | 22 s | 40.4 s later | 271.8 s |
| ~3.5 min (hand deploy, Task 4) | | 1-2 min later | |

**Why:** `frontend` keeps one gRPC connection per service, to its ClusterIP. With no pod behind it, Cilium refuses the connection (`dial tcp 10.96.136.193:7070: connect: connection refused`). After each failed attempt the client waits longer before the next one (1 s, then 1.6 times more each time, with some randomness, up to 120 s: the gRPC defaults, which no service changes), and in between every call fails at once with the last error, without trying. When the pod comes back, no one tries again until the current wait runs out, so the longer the outage, the longer the errors last after it: up to 2 min with the service up. The same backoff, at its first steps, is behind the 1.0 and 2.6 s of faults 2 and 3: one or two refused attempts.

**Signals:** the pod is ready and its logs show no requests, while `frontend` keeps logging `Unavailable` with `connection refused` to the ClusterIP. Kubernetes counts the service as recovered; the user doesn't.

**What changes it:**

- Two replicas (the resilience factor): a single dead pod no longer leaves the Service empty.
- The mesh: the app connects to its own sidecar, which always accepts. To check in the mesh block.
- Not the code: the clients could shorten the backoff (`grpc.WithConnectParams`), but the services are frozen, and the experiment measures the defaults.

For the experiment, this backoff is the gap between its two recovery times, until the pod is ready and until the user is served. The pod took 22 s to get ready while it listened after ~4 s: `initialDelaySeconds: 15` of its readiness probe and then a check every 10 s (probe review, Task 9).

## 5. OOMKilled

**Provoked:** `redis-cart` filled with fake carts until it went over its memory limit of 256Mi. Unless told, Redis has no memory limit of its own (`maxmemory 0`), and it saves a snapshot to `/data`, an `emptyDir`, every so many writes.

```sh
kubectl apply -n lab -f kind/lab/redis-fill.yaml       # 1000 carts of 1 KB at a time, ~5 MB a second
kubectl logs -f -n lab redis-fill
kubectl delete -n lab -f kind/lab/redis-fill.yaml
```

**What the user saw**, with 50 page loads a second in the background:

| | The user saw |
|---|---|
| Redis growing from 25 to 235 MB in 45 s | p95 up to 200 ms, slowest 400 ms |
| Killed at ~235 MB of data, restarted at once in the same pod | 503 for 5.1 s |
| Killed again 28 s later, since the filler was still writing | 503 for 18.5 s: the kubelet waited 14 s before starting it again |

A container that keeps dying waits longer each time before it starts again, the same back-off as `CrashLoopBackOff` (fault 1).

**Signals:**

- `kubectl describe pod`: `Last State: Terminated`, `Reason: OOMKilled`, `Exit Code: 137`, and `RESTARTS` going up. Same pod, same IP.
- The kernel log of the node: `oom-kill:constraint=CONSTRAINT_MEMCG` and `Memory cgroup out of memory: Killed process 336216 (redis-server) total-vm:360044kB, anon-rss:260396kB`. `CONSTRAINT_MEMCG` means the limit of the container, not the node running out of memory.
- Before the kill, the container slows down: close to the limit, the kernel takes back pages of its file cache and code on each allocation. In a first try, a batch of writes that had taken 4 s took 1 min 39 s at 255 of 256 MiB, and a `kubectl exec` into the container was killed itself (`signal: killed (possibly OOM-killed)`): what runs in a container counts in its memory.

```sh
kubectl describe pod <pod> -n boutique             # Last State, Reason, Exit Code
docker exec <node> dmesg | grep -i oom             # the kernel's side
```

**The data.** Redis came back with the last snapshot in its `emptyDir`, which survives a restart of the container (not a new pod). In the first try it was 5 minutes old (`RDB age 323 seconds`, 20 003 carts of ~200 000): every cart changed since was lost, and a user would see an old cart, not an error. The process writing a newer snapshot died with Redis, since the kernel kills the whole container, and left a 10 MB `temp-*.rdb` on the volume.

**While Redis hung** (that first try, where large Lua scripts also blocked it): `frontend` gave up on `cartservice` at its 5 s deadline (504); `cartservice` answered `Unavailable` at once once its Redis client gave up the connection (503, `No connection is active/available`); and one 429, when `cartservice` reset calls with `ENHANCE_YOUR_CALM` as `frontend` cancelled many at the same moment, most likely Kestrel's guard against floods of cancelled streams. `frontend` translates that `ResourceExhausted` into "too many requests", for something the user didn't do.

**Fix:** a memory limit of Redis's own, below the container's, and no snapshots (Task 8):

```sh
kubectl patch deployment redis-cart -n boutique --type=json \
  -p '[{"op":"add","path":"/spec/template/spec/containers/0/args","value":["redis-server","--save","","--maxmemory","200mb","--maxmemory-policy","volatile-lru"]}]'
```

With the same filler for 78 s, Redis stayed at 200 MB by evicting the least recently used carts with an expiry (all of them have one: 48 h), 155 225 of them; the container stayed at 217 of 256 MiB, with no restarts, and the user saw nothing. When Redis fills, the oldest carts go, not all of them and not the service.

**The JVM of `adservice`** (pending from Task 8). Its heap isn't what takes its memory. At 50 page loads a second, about 55 ads a second, with its limit of 300Mi:

| | Measured |
|---|---|
| Collector and maximum heap the JVM picks | Serial GC and 126 MiB, its own default: 25 % of the limit, 75 MiB, is less |
| Maximum heap with `-XX:MaxRAMPercentage=75` | 226 MiB |
| Heap in use | 6 MiB after each collection, 8 MiB reserved |
| Collections | One every ~7 s, under 2.5 ms each, none of the whole heap in 3 min |
| Memory of the process | ~91 MiB, almost all outside the heap: code, threads, network buffers |

```sh
kubectl exec -n boutique deploy/adservice -- /opt/java/bin/java -XX:+PrintFlagsFinal -version | grep -E ' (MaxHeapSize|UseSerialGC) '
kubectl set env deployment/adservice -n boutique JAVA_OPTS=-Xlog:gc:stdout:uptime   # lines that aren't JSON: only to measure
```

The first command starts a second JVM in the same container, which sees the same limit. `MaxRAMPercentage` isn't needed.

## 6. Pending for resources or quota

A pod can be refused in three places, and only one of them leaves a `Pending` pod:

| Who says no | Provoked | What there is | Where it shows |
|---|---|---|---|
| The scheduler | A fourth replica of [`big.yaml`](../kind/lab/big.yaml), 4 CPU each | A `Pending` pod: `0/4 nodes are available: 1 node(s) had untolerated taint(s), 3 Insufficient cpu` | The events of the pod |
| The `LimitRange` | A container with a CPU limit of 2, over its maximum of 1 | No pod: `maximum cpu usage per Container is 1, but limit is 2` | The answer to `kubectl apply` |
| The `ResourceQuota` | A Deployment of 8 replicas where 4 fit | No pod, and the Deployment at `4/8` | The events of the ReplicaSet: `FailedCreate ... exceeded quota: lab, requested: pods=1, used: pods=5, limited: pods=5` |

```sh
kubectl apply -n lab -f kind/lab/big.yaml && kubectl scale deployment/big -n lab --replicas=4
kubectl apply -n lab -f kind/lab/quota.yaml                          # the LimitRange and the ResourceQuota
kubectl create deployment many -n lab --image=registry.k8s.io/pause:3.10 --replicas=8
kubectl get events -n lab --field-selector reason=FailedCreate
```

**The scheduler counts requests, not use.** The three `big` pods used no CPU and still took 4 of the 8 CPU of each worker. `Insufficient cpu` means that no single node has room for the requests of the pod: ~10 CPU were free, but 3.3 on each worker. The taint is the control plane's, which takes no pods of the app.

**The `LimitRange` fills in.** A container that sets no resources gets its defaults (here 100m and 64Mi requested, 200m and 128Mi of limit), so the pod is Burstable, not BestEffort, and its annotation `kubernetes.io/limit-ranger` says so. Without a `LimitRange`, a quota on CPU and memory rejects such a pod: `failed quota: lab: must specify limits.cpu for: pause; ...`. A pod being deleted counts in the quota until it's gone.

**An exact quota on the shop.** `kubectl create quota boutique -n boutique --hard=pods=13` leaves room for the 13 pods there were, and no more. On `productcatalogservice`:

| | No quota | Exact quota |
|---|---|---|
| Rollout | Done | Stuck: the new ReplicaSet at `DESIRED 1`, `CURRENT 0`, and `ReplicaFailure=True FailedCreate` in the Deployment. The old pod keeps serving: the user sees nothing, and the new version never comes |
| `kubectl delete pod` | Ready in ~1 s, 503 for 2.8 s | `FailedCreate` while the old pod stops; ready in 1.5 s, 503 for 2.4 s |
| `kubectl delete pod`, with a 5 s `preStop` pause | Ready in 1.2 s, nothing (2 of 2) | Ready in 6.3 s (2 of 2), 503 for 2.3 s and 2.9 s |

A rollout needs one more pod for a while (`maxSurge`), and a deleted pod counts until it's gone, its pause included. So an exact quota stops rollouts without a sound, and makes the replacement of a pod wait for the old one: the pause that spares the user errors (fault 3) then costs them errors. **Fix:** room in the quota for one more pod per Deployment, in requests and limits as well as in the count.

## 7. CPU throttling

A CPU limit works in periods of 100 ms: with 200m, a container may use 20 ms of CPU in each, across all its threads, and then waits for the next period, even if the node has CPU to spare. The kernel counts the periods in which that happened.

**Provoked:** 50 page loads a second with the limits of the manifests, then lower limits for `cartservice`, changed on the running pod with no restart (in-place resize):

```sh
kubectl patch pod <pod> -n boutique --subresource resize \
  -p '{"spec":{"containers":[{"name":"server","resources":{"requests":{"cpu":"50m"},"limits":{"cpu":"50m"}}}]}}'
```

| Container and CPU limit | CPU used | Periods throttled | User p50 / p95 |
|---|---|---|---|
| None under load (idle, the user alone) | | 0 % | 9 / 12 ms |
| `frontend`, 200m (the manifests) | 202m | 92 % | 8 / 73-86 ms |
| `frontend`, no limit | 247m | | 7 / 10-13 ms |
| `cartservice`, 300m (the manifests), `frontend` with no limit | 58m | 0 % | 7 / 10-13 ms |
| `cartservice`, 100m | 55m | 12 % | 8 / 12-18 ms |
| `cartservice`, 50m | 47m | 33 % | 8 / 66-99 ms |
| `cartservice`, 20m | 21m | 79 % | ~90 / 103-185 ms |

- **The user pays in the tail first.** `frontend` needed a quarter more than its limit: the median didn't move and the p95 grew 7 times, with the slowest requests at ~100 ms, a whole period. The median moves too only when a container gets far less than it needs.
- **A container is throttled below its limit.** `cartservice` used about half of its 100m and was throttled in 12 % of the periods: the work comes in bursts, and a burst spends the share of a period in a few ms.
- **Steady throttling doesn't fail the probes:** a health check needs very little CPU. None failed, even at 20m, and every liveness check of `frontend`, before and while it was throttled at 92 %, took under 0.1 s.
- **A cold start does.** The case of `cartservice` in fault 2, now under load:

| `cartservice` starting under load | CPU used in its first 40 s | Periods throttled | First liveness check | Slowest request of the user once it got traffic |
|---|---|---|---|---|
| 300m (the manifests) | 68m | 64 % | Failed (7 of 7 starts so far) | 1.5 s |
| No CPU limit | 150m | | Passed | 0.3 s |

.NET compiles the code of each call the first time it runs, and needs a burst of CPU for it, which the limit spreads over many periods.

**Signals:** the p95 of the user grows and the median doesn't; the slowest requests cluster at ~100 ms; the CPU used is close to the limit, or not. Nothing in the events or the logs: no restart, no error. The counters are in cAdvisor, on the kubelet of the pod's node:

```sh
kubectl get --raw /api/v1/nodes/<node>/proxy/metrics/cadvisor |
  grep -E 'container_cpu_(usage_seconds|cfs_periods|cfs_throttled_periods)_total' | grep 'pod="<pod>"'
```

**Fix:** limits sized from the use measured at the load of the campaign, with room. Those of the manifests come from Google's original and already fall short at 50 page loads a second (Task 8).

## 8. Noisy neighbor

**Provoked:** [`noisy.yaml`](../kind/lab/noisy.yaml), stress-ng keeping 8 CPU threads busy on the node of `frontend` (pod affinity), with 20 page loads a second in the background, so that the limit of `frontend` throttles it little:

| The neighbor | CPU it used | User p50 / p95 |
|---|---|---|
| None | | 9-11 / 14-39 ms |
| No requests, no limit (BestEffort) | 7.9 CPU, the whole machine | 10-11 / 15-20 ms |
| Requests 4 CPU, no limit | 7.0 CPU | 60-70 / 106-130 ms |
| Requests 4 CPU, limit 4 | 4.0 CPU, throttled in every period | 7-8 / 39-42 ms |

**Why the first one does no harm:** when CPU is short, the kernel shares it among the pods of a node in proportion to their CPU requests, the weight the kubelet gives their cgroups. A pod that requests none gets what the others leave, however much it wants. Requesting 4 CPU, the neighbor weighs 40 times as much as `frontend`, which requests 100m, and wins. With a limit, it can't take more than 4 of the 8, and what is left is enough. The p95 still grows a bit, since in kind all the nodes share the cores of the same machine.

**Signals:** the latency of the user grows while the pods of the shop use no more CPU than before, and their own limits throttle them no more (here less: `frontend` used 81-83m, against 165m without the neighbor): the CPU of the node went elsewhere. `kubectl describe node` lists the requests of the neighbor, and cAdvisor its use.

**For the experiment (E3):** for CPU, a neighbor without requests is no neighbor, in any scenario: it has to request CPU in all four. Then a `LimitRange` whose default limit is below that request rejects the pod (`must be less than or equal to cpu limit of 200m`). How much it requests and what limit B and D give it is to be decided in Task 12.
