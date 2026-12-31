# Resilience

The fifth block of Task 4: what a second replica does and doesn't do without the mesh, a replica that fails while it stays `Ready`, the resilience factor by hand, the kill of E2 and the probes on a restart. Everything was done by hand with `kubectl` on the kind cluster, with the watch pod and 20 page loads a second in the background ([`kind/load/`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#load-the-shop); at 50, `frontend` saturates at its CPU limit), using the patches and files of [`kind/lab/`](https://github.com/pgr866/microservices-demo/tree/e6da8edb/kind/lab). The faults provoked are in the [fault catalog](../fault-catalog.md) (14 and 15, and additions to 2, 3 and 10), with their commands and signals. This note keeps the model, the measurements side by side, and what they mean for the experiment.

## What it is

**A replica serves its clients, not a share of the calls.** A Service balances connections: Cilium chooses a backend when a connection opens, and the connection keeps it. `frontend` opens one gRPC connection per service and sends every call over it, so with two replicas one gets all the calls of `frontend` and the other only what other clients send it, or nothing: 87m of CPU against 1m, its probes, for `currencyservice`. Two `frontend`s split it by chance: each has its own connection, on one replica or the other. After a kill, every client of the dead replica reconnects while its replacement isn't ready, so they all end on the survivor, and the new pod gets no client until something reconnects.

**Three probes, two decisions.** The readiness probe decides whether a pod gets new traffic; the liveness probe, whether the kubelet restarts its container; the startup probe holds the other two until the app has started. They all come from the kubelet on the pod's own node, by another way than the callers, so a pod can answer its probes and not its callers: a gray failure. A pod that fails its readiness probe leaves the Service for new connections only: Cilium keeps it as `(maintenance)`, and the open connections keep going there.

**The resilience factor** (scenarios C and D), by hand over the manifests ([`resilience.yaml`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/lab/resilience.yaml), [`pdb-shop.yaml`](../../kustomize/components/resilience/pdb-shop.yaml)):

| Piece | What it protects against |
|---|---|
| Two replicas of each of the ten services (`redis-cart` stays at one) | A dead pod leaves the Service empty, and the user waits for a new pod and for the reconnect backoff (fault 4) |
| Spread by node ([`spread.yaml`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/lab/spread.yaml)) | Both replicas lost with one node |
| A PDB of one ready pod per service | A drain or an upgrade that takes both at once (fault 9); not a kill |
| A 5 s `preStop` pause | The old pod closing before it is out of the Service (fault 3) |
| Startup probes (probe review, Task 9) | A slow start, or an initial delay longer than the start, adding to the outage |

**Two ways to kill a pod.** Chaos Mesh's pod-kill with no grace period removes the pod from the API at once, and a new pod replaces it; on the node the app still gets SIGTERM, and closes in order. Its container-kill is a crash: SIGKILL of the process, and the same pod restarts its container, with the same IP, and waits longer each time it dies again within 10 min (10 s, 20 s, the back-off of fault 1).

## How it fails

What the user (the [`watch`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#watch-the-shop) pod) saw in each case:

| Event | The user saw | Why |
|---|---|---|
| Kill of the replica of the catalog or the currency that `frontend` used, of two | 503 for 1.0 s in 3 of 9, nothing in 6 | The reconnect hit the pod being stopped, or went to the other one |
| Kill of the other one | Nothing (4 of 4) | No call of `frontend` went there |
| The replica `frontend` used, closed in silence | 504 for 15.6 min | The replica stayed `Ready`; `frontend` waited on its connection until its own TCP gave up |
| The same, refusing its callers | 503 for 1.0 s | The reset made `frontend` reconnect, and the reconnect found the other one |
| The same, frozen | 504 for 60.6 s; 112.3 s with no liveness probe | Out of the Service after 20-30 s, but the open connection stayed on it until the restart killed it |
| The other replica, closed or refusing | Nothing | No client of the watch used it |
| Pod-kill, one replica: catalog / currency | 503 for 2.3-2.8 s / 14.8-18.2 s | New pod ready after ~1 s / ~11 s, then the reconnect backoff |
| Pod-kill, the resilience factor | One failed request in 2 of 6, 0-2 failed pages per kill | The other replica served; the pause cut to ~1 s |
| Container-kill, the resilience factor | Up to 2.9 s in 2 of 6, up to 52 failed pages | The dead pod was still ready in the Service for a moment |
| Kill of `cartservice`, `frontend`, `currencyservice`, one replica, with a startup probe | Outage cut to a fifth or less (43 to 9 s for the cart) | Ready as soon as the app listens |

Four lessons come out of it:

1. **Without the mesh, a second replica is a spare, not a half.** It takes over when the first dies, and that is what the resilience factor needs from it: with two replicas the user barely saw a kill. But it doesn't share the work, and after every kill everyone piles onto the survivor.
2. **A failure that answers is cheap; one that is silent is not.** The same replica, cut off from its callers, cost 1 s when it refused them and 15.6 min when it dropped their packets. A refusal breaks the connection and `frontend` reconnects; a drop leaves it waiting, and only `frontend`'s TCP, after ~15 min of retransmissions, ends it.
3. **Kubernetes counts a replica out before the user does.** A frozen replica left the Service after 20-30 s, and `frontend` stayed on it until the restart killed the process (60 s) or it was thawed. Taking a pod out of the Service only stops new connections.
4. **The probes are part of the outage.** With one replica, the user waits for the pod to be ready and then for the reconnect backoff, which grows with the outage: initial delays and a 10 s wait after a failed first check made it 3 to 5 times longer than the start of the app.

## How it is measured

- **What the user sees:** the `watch` pod, and the failed pages in the logs of `frontend` (`"severity":"error"`), which include the load.
- **The work of each replica:** its CPU in cAdvisor, between two samples by their own timestamps ([`kind/README.md`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#load-the-shop)), and the connections in its sockets, by client ([`kind/README.md`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#a-pods-connections)).
- **The two recovery times:** the last transition of the `Ready` condition of the new pod (to the second) and the next `200` of the watch ([`kind/README.md`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#the-resilience-factor-by-hand)).
- **A gray failure:** the replica ready, its checks successful (`prober_probe_total` of the kubelet), while `frontend` logs errors for one service; a hung connection in `frontend`'s sockets (`ss -tnoi`, with its retransmissions); the state of each backend in `cilium-dbg service list` (`active`, `maintenance`).
- **The probes on a restart:** the `Unhealthy` events of the new pod, and the time of each check that passed in the kubelet's probe metrics ([`kind/README.md`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#probes-on-a-restart)).

## What it means for the experiment

- **E2, the kill (decided):** pod-kill with no grace period, as AGENTS.md had it. The effect of security on the recovery (H4b, that the admission webhooks and `verifyImages` slow down the creation of the replacement) only shows when a new pod is created, which a container-kill never does; and a container-kill depends on whether that container died in the last 10 min. The crash stays in the fault catalog as a qualitative case: with two replicas it cost more than the pod-kill.
- **E2, the service (decided):** `productcatalogservice`. Its new pod is ready in ~1 s with the probes of the manifests, so the recovery measures Kubernetes and the admission of the new pod, and with one replica the user's outage was steady (2.3-2.8 s). The ~11 s of `currencyservice` are a probe that waits 10 s after a failed first check, which the probe review cuts to ~3 s in C and D: the factor would mix the probe with the replicas, and its outage varied more (14.8-18.2 s) with the reconnect backoff. What `currencyservice` had for it, more calls per page, matters less when the campaign counts pages.
- **Without the mesh, E2 would split in two.** Killing one of two replicas at random hits the one `frontend` uses half the time. With the mesh in the four scenarios, Envoy balances each request, and each replica carries half (checked in the mesh block).
- **E2b depends on the kind of failure.** Without the mesh, a refusing replica cost 1 s and a silent one 15.6 min. With the mesh, C′ (no circuit breaker) keeps sending half the requests to the bad replica either way; with a drop, they wait for a deadline, and the circuit breaker only ejects the replica if Envoy gives up before `frontend` does ([E2b](../experiment.md#experiments)). Chaos Mesh's partition drops ([chaos.md](chaos.md)).
- **The probe review goes in the resilience component; the margin of `cartservice` and `adservice`, in the base (decided).** Startup probes cut the recovery of `cartservice` from 31 to 6 s, `adservice` from 31 to 9 s, `frontend` from 11 to 1.5 s, and `currencyservice` from 11 to 3 s: a resilience effect. But the first checks of `cartservice` fail under its CPU limit, and limits are only in B and D: left to the resilience component, B would keep a probe one failure from a restart and a readiness check that costs 10 s, and its recovery would pay for the probe, not for security (H4b). A `timeoutSeconds: 3` on both probes of `cartservice`, the same in the four scenarios, removed the failures without changing what the resilience factor measures. `adservice` failed its first liveness check too (4 of 4, just over 1 s), and with the same fix none in 3 of 3. Both are in `kustomize/base`.
- **A frozen pod is still the case for the mesh.** Kubernetes restarted it after 30 s of failed checks and 30 s of grace; whether the sidecar ends the hung connection sooner is to be checked in the mesh block, with the node that hangs of fault 11.
- **One patch for every service:** a spread by node with an empty `labelSelector` and `matchLabelKeys: [app, pod-template-hash]`. The same key in both is refused for every new pod, not for the Deployment (fault 10). In Task 8, Kustomize can give each Deployment its own selector instead.
