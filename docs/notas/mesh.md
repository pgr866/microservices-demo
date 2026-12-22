# Mesh

The seventh block of Task 4: Istio in sidecar mode on the kind cluster, without the security factor. What the proxy needs to work on top of Cilium, what it changes in the faults of the earlier blocks, its retries and its circuit breaker, and what the mesh itself costs. Everything was done by hand with Helm, `kubectl` and the files of [`kind/lab/`](https://github.com/pgr866/microservices-demo/tree/e6da8edb/kind/lab), with the watch pod and 20 page loads a second in the background ([`kind/load/`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#load-the-shop)), the watch and load pods in the mesh as well. mTLS `STRICT`, `AuthorizationPolicy`, and the sidecar under Kyverno, the `LimitRange` and the shop's NetworkPolicies come in the next block. The faults provoked are in the [fault catalog](../fault-catalog.md) (19 and 20, and additions to 3, 4, 11, 13, 14, 15 and 17), with their commands and signals. This note keeps the model, the measurements side by side, and what they mean for the experiment.

## What it is

**A proxy next to each app.** In sidecar mode, each pod of a namespace labeled `istio-injection=enabled` gets one more container when it is created, the proxy (Envoy), and every connection in or out of the pod goes through it. `istiod` gives each proxy its config (the Services, their pods, the rules) and a certificate with the identity of the pod. Nothing changes in the apps: `frontend` still calls the ClusterIP of each Service, and its proxy takes the call.

**What it adds to the Services of Kubernetes.** A Service balances connections, once, when each one opens; the proxy balances requests, one by one, over the pods that are ready, and knows what happened to each: it can retry, cut a request at a deadline, and eject a pod that keeps failing (the circuit breaker). Kubernetes only stops sending traffic to a pod when its readiness probe fails; the proxy, when its requests fail.

**Three pieces, installed with Helm** ([`argocd/scenarios`](../../argocd/scenarios/templates)), the same charts and values that will go to AKS:

| Piece | What it does |
|---|---|
| `base` | The CRDs of Istio (`DestinationRule`, `VirtualService`, ...) |
| `istio-cni` | A DaemonSet that writes, in the network namespace of each new pod, the rules that send its traffic to the proxy; chained after Cilium in the CNI config of each node |
| `istiod` | The control plane, and the webhook that adds the proxy to each new pod ([`istiod-values.yaml`](../../kind/istiod-values.yaml)) |

**Native sidecars.** The proxy is an init container that keeps running (`restartPolicy: Always`): the kubelet starts it before the app, holds the app until it is ready, and stops it after the app. A Job ends when its app does, proxy included. The kubelet's probes go to the proxy's agent, which checks the app from inside the pod.

**What it needs from Cilium.** The proxy must see the ClusterIP of the Service, not a pod IP that Cilium already chose: then it knows the service and balances each request itself. Cilium resolves Services at the socket only for host-network processes (`socketLB.hostNamespaceOnly`), and lets `istio-cni` add itself to its CNI config (`cni.exclusive: false`), both in [`cilium-values.yaml`](../../kind/cilium-values.yaml) since the first block. What happens without the first was tried later, for the cluster of AKS, where it can't be chosen ([azure-session.md](azure-session.md#broken-on-purpose)).

## How it fails

What the user (the [`watch`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#watch-the-shop) pod) saw, with two replicas of `productcatalogservice` unless said otherwise:

| Event | Without the mesh | With the mesh |
|---|---|---|
| Which replica works | The one `frontend` connected to; the other only for other clients | Both, 3464 and 3449 requests in a minute |
| A `Service` with no pod for 30 s / 2 min (`cartservice`, one replica) | Served 18.8 s / 40.4 s after the new pod was ready | Served in the same second the pod was ready |
| Pod-kill, one replica | 503 for 2.3-2.8 s; new pod ready in ~1 s | 503 for 2.8-3.5 s; new pod ready in ~3 s |
| Pod-kill, two replicas | One failed request in 1 of 3 | Nothing in 3 of 3 |
| Rollout, two replicas | Nothing | Nothing in 2 of 2 |
| A frozen replica | 504 for 60.6 s, until the liveness probe restarted it | Errors for ~30 s, until it was no longer ready |
| A replica that refuses its callers, Istio's default retries | | Nothing failed; the median page from 30 to ~76 ms |
| The same, no retries, no circuit breaker (C′), 90 s | 503 for 1.0 s | 1322 failed pages; 417 of the user's requests with 503 |
| The same, circuit breaker (C), 90 s | | 19-21 failed pages; 5-7 with 503 |
| A replica that drops in silence, C′, 90 s | 504 for 15.6 min | 466 failed pages, and 68 after it ended; 20 with 503 |
| The same, C, 90 s | | 30 failed pages; one with 503 |

Without the mesh, the frozen, refusing or dropping replica was the one `frontend` used (fault 15): a refusal moved its single connection to the other replica for good, and a drop held it until its TCP gave up. With the mesh, every fault hits half the calls, whichever replica it is on. The drops and refusals with the mesh have the deadlines of fault 20 (1 s to connect, 1 s per call to the catalog); without them, the drop cost 273 failed pages in 60 s and 243 after it ended, and 228 in 90 s with the circuit breaker.

Five lessons come out of it:

1. **The proxy has to see the Service.** It did on Cilium: the app's connection goes to the ClusterIP, the proxy's to each pod. Had Cilium resolved the Service in the pod, the proxy would only have passed each connection through to one pod, with no balancing and no circuit breaker, and nothing would have said so.
2. **With the mesh, a second replica is a half.** The proxy chooses a pod for each request, so both replicas work, and the reconnects of fault 4 are gone: `frontend` talks to its own proxy, which never refuses it. The two recovery times of E2 meet: the user is served as soon as the new pod is ready. What the mesh adds is the start of the proxy, ~2 s before the app.
3. **Retries hide faults.** Istio retries twice by default, on the client and towards the app: a replica that refused every connection cost the user no error at all, only pages 2.5 times slower. For the experiment they are off in the whole mesh, and the errors come back.
4. **The proxy only counts what it gives up on.** A refusal is a failure at once. A drop is a wait, and with no deadline of its own the proxy waits as long as `frontend` does, 5 s, and often only sees a cancelled request. With 1 s to connect and 1 s per call, it always gives up first, and the circuit breaker ejects the replica within about a second.
5. **The circuit breaker is what makes a gray failure cheap.** Without it, half the calls keep going to a replica Kubernetes calls ready; with it, a few requests per ejection: 15 to 70 times fewer failed pages here. Each client's proxy decides on its own, and a replica that is still bad comes back after 30 s, fails a few requests, and goes out for 60 s.

## What the mesh costs

The shop at 20 page loads a second, one replica per service, with and without sidecars (variant A0 of E1, which tells the cost of the mesh from that of the factors), 3 min of the watch and 1 min of CPU and memory each:

| Two rounds each | Without sidecars (A0) | With sidecars (A) |
|---|---|---|
| Median page (p50 of the watch) | 11 ms, 11 ms | 30 ms, 29 ms |
| Slowest pages (p95) | 38.5 ms, 19 ms | 38 ms, 37 ms |
| CPU of the shop | 506m, 497m | 359m of the apps + 528m of the proxies; 361m + 488m |
| Memory of the shop | 273 MiB, 277 MiB | 267 MiB + 372 MiB; 237 MiB + 385 MiB |
| `frontend` | 172-173m of its limit of 200m, throttled in 21-24 % of the periods | 127m, throttled in 1 of 609 periods; its proxy, 222m |
| Control plane | | `istiod` 80-83 MiB and ~3m; `istio-cni` ~21 MiB per node |

- **~19 ms more for the median page.** A page is several calls between services, and each one goes through two proxies, the caller's and the callee's, on top of the user's own request through the proxies of k6 and `frontend`.
- **The slowest pages didn't get slower, by chance of the limits.** Without the mesh, `frontend` ran at its CPU limit of the manifests (200m) and was throttled in a fifth of the periods (fault 7), which made its slowest pages vary from round to round (19 and 38.5 ms). With the mesh, part of its work moved to its proxy, which has no such limit: the app used 127m and was almost never throttled. The comparison of the slowest pages mixes the cost of the mesh with that limit, which Task 8 sizes again.
- **~70 % more CPU and ~350 MiB more memory** for the 11 proxies, ~35 MiB each, plus `istiod` and `istio-cni`. The CPU of a proxy follows its traffic: `frontend`'s, which sees every page and every call, took as much as its app.
- **Enough room in the pool `app`.** At 20 page loads a second the shop with its proxies used under 0.9 CPU and ~0.6 GiB; the 21 pods of D would add ~0.35 GiB of proxies. What wouldn't fit are the proxy's default reservations: 100m each would reserve 2.1 CPU for the 21 proxies of D, which with the requests of the manifests (2.5 CPU) is more than the ~3.8 CPU of two `D2s_v5`. With the 20m and 64 MiB of [`istiod-values.yaml`](../../kind/istiod-values.yaml), measured, they reserve 0.4 CPU. No extra node for the mesh, to confirm in AKS with the rate of the campaign.

## How it is measured

- **What the user sees:** the `watch` pod, and the failed pages in the logs of `frontend` (`"severity":"error"`), which include the load. With the mesh, `frontend`'s errors say who gave up: `no healthy upstream` (no ready pod), `upstream request timeout` (the proxy's deadline), `context deadline exceeded` (`frontend`'s).
- **What the proxy did:** its admin API, from its own container (`pilot-agent request GET ...`): `clusters` for each endpoint of a service, with its requests, errors and `failed_outlier_check` when ejected; `stats` for the counters of each service (retries, connections failed or timed out, requests cut, ejections), which [`istiod-values.yaml`](../../kind/istiod-values.yaml) keeps; `config_dump` for the config it got. Two readings, before and after, give what a test did:

  ```sh
  kubectl exec -n boutique-c <frontend pod> -c istio-proxy -- pilot-agent request GET clusters | grep 'outbound|3550||productcatalogservice' | grep -E 'rq_total|rq_error|health_flags'
  kubectl exec -n boutique-c <frontend pod> -c istio-proxy -- pilot-agent request GET stats | grep 'outbound|3550||productcatalogservice' | grep -E 'ejections_(active|enforced_total)|rq_timeout|connect_(fail|timeout)'
  ```

- **Whether the proxy sees the Service:** the connections of the pod by process (`ss -tnp` in its network namespace): the app to the ClusterIP, `envoy` to the pods.
- **The start and stop of the sidecar:** the start times in the status of the pod, and the logs of both containers with timestamps through a delete.
- **What the mesh costs:** cAdvisor for the CPU and memory of each container (`istio-proxy` apart from the app), and the latency of the watch.

## What it means for the experiment

- **Istio 1.32.0, sidecar mode, `istio-cni`, native sidecars (decided).** Supported on Kubernetes 1.33 to 1.37 until ~June 2027, past the campaign; installed with Helm from `https://blob.istio.io/istio-release/charts` (the older repo stops at 1.30.8). Without `istio-cni`, the init container of each pod needs `NET_ADMIN` and `NET_RAW` and runs as root, which Pod Security Admission at `restricted` rejects in B and D (fault 17): it goes in the four scenarios. Native sidecars are the default since 1.27, and set in the values all the same.
- **No retries, for the whole mesh (decided).** In the values of `istiod`, outbound and inbound, so the four scenarios and the clients outside the shop (k6, the e2e Job, the Gateway) have none, with no `VirtualService` per service to forget (fault 19).
- **Deadlines of the proxy below `REQUEST_TIMEOUT` (decided).** 1 s to open a connection, for the whole mesh, and 1 s per call to `productcatalogservice`, the service of E2 and E2b, in a `VirtualService` that goes in the four scenarios: a call took ~1 ms, and 38 ms the slowest in a thousand. Without them, a replica that drops is only counted when the proxy wins its race with `frontend` (fault 20). To check against the latency at the rate of the campaign in the pilot.
- **The circuit breaker (decided), in the resilience component** ([`circuit-breaker.yaml`](../../kustomize/components/resilience/circuit-breaker.yaml)): eject after 5 failures in a row (under 0.1 s for the bad replica at this rate; fewer would eject for a blip), 30 s the first time and longer each time after (each return of a bad replica costs a few requests), never more than half the replicas (with two, the other always serves), checked every second. Istio leaves the panic threshold off, so one replica of two out doesn't send traffic back to it. The cap of open requests, 100, never acted, even with both replicas frozen: the deadline of 1 s keeps the open requests at about the calls of one second, a few dozen here. It is provisional: set it with the rate of the campaign, above what one second of calls to the catalog opens, so that it only acts when the whole service hangs.
- **E2 with the mesh.** Each replica gets half the requests, so killing either is the same, and the user's outage with one replica is now the time until the new pod is ready, ~3 s, ~2 s of it the start of the proxy: the same in the four scenarios. With two replicas, a pod-kill cost nothing.
- **E2b with the mesh.** C against C′ shows the circuit breaker clearly in kind, for a refusal and for a drop. Chaos Mesh's partition drops ([chaos.md](chaos.md)); with the deadlines, either is ejected. Each client's proxy ejects on its own: the user's pages depend on `frontend`'s.
- **The counters of the proxy for the metrics of Task 14.** Istio drops Envoy's counters per service by default; the values keep those of retries, deadlines, failed connections and ejections, which Prometheus will read from each proxy (`envoy_cluster_outlier_detection_ejections_enforced_total` for H4c, whether the circuit breaker cuts the errors of a gray failure).
- **The test pods reach `istiod`.** The NetworkPolicies of the e2e, watch and load pods let them out to `istiod` on 15012: without it the proxy never got ready and, as a native sidecar, held k6 (fault 13). The shop's own policies with the mesh come in the next block.
- **Still open:** the Cilium of AKS with the sidecar (Azure session 1); the node that hangs with the mesh (not part of the campaign). The limits of the proxy against the `LimitRange` of B and D, mTLS `STRICT` and `AuthorizationPolicy` are in the [next block](mesh-security.md).
