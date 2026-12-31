# Mesh with security

The eighth block of Task 4: the security factor of scenarios B and D with the Istio mesh. What the proxy needs to pass the admission of B and D, the NetworkPolicies of the shop with the mesh, mTLS `STRICT`, `AuthorizationPolicy` by identity, lateral movement layer by layer, and what all of it costs. Everything was done by hand with Helm, `kubectl` and the files of [`kind/lab/`](https://github.com/pgr866/microservices-demo/tree/e6da8edb/kind/lab), with the watch pod and 20 page loads a second in the background ([`kind/load/`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#load-the-shop)), both in the mesh. It is the last part of the security factor before Kustomize (Task 8); Prometheus, Chaos Mesh, the Gateway and `verifyImages` come later. The faults provoked are in the [fault catalog](../fault-catalog.md) (21 to 24, and additions to 3 and 16), with their commands and signals; the commands, in [`kind/README.md`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#the-mesh-with-the-security-factor). This note keeps the model, the measurements side by side, and what they mean for the experiment.

## What it is

**The proxy is one more container for the admission.** Istio adds the proxy and its init container (`istio-validation`) to each pod as it is created, by a mutating webhook, before the checks of B and D: the maximums of the `LimitRange`, Pod Security Admission, Kyverno and the quota see the pod with the proxy in it ([security note](security.md)). The template of a Deployment has no proxy, so Kyverno, which also checks templates, accepts a Deployment whose pods it will refuse.

**mTLS, already on.** Between two pods with the proxy, the traffic is mutual TLS in the four scenarios: each proxy shows a certificate with the identity of its pod (its ServiceAccount, `spiffe://cluster.local/ns/<namespace>/sa/<name>`), checks the other's, and the conversation is encrypted. By default (`PERMISSIVE`) the proxy that is called also accepts plain text, from a client without a proxy. `STRICT` takes that away: no certificate of the mesh, no connection.

**AuthorizationPolicy: who, not where from.** A NetworkPolicy knows a pod by its labels and IP, and Cilium enforces it on the node; an `AuthorizationPolicy` knows the caller by the identity in its certificate, and the proxy of the pod that is called enforces it. `istiod` signs a certificate only for a pod that runs as that ServiceAccount, with a token of it.

**Three layers against a pod that shouldn't reach a service:**

| Layer | What it checks | Who enforces it | How it refuses |
|---|---|---|---|
| NetworkPolicy | Labels of the caller, port | Cilium, on the node | Drops the packets: the caller waits |
| mTLS `STRICT` | That the caller has a certificate of the mesh | The proxy that is called | Resets the connection at once |
| `AuthorizationPolicy` | Which identity the caller has | The proxy that is called | 403 for HTTP and gRPC; for TCP, the connection closed as it opens |

## How it fails

| Event | What happened | Why |
|---|---|---|
| The sidecar label on B, and a restart of every Deployment | Accepted; no new pod got in; the user saw nothing | The `LimitRange` refused the proxy's limit of 2 CPU; Kyverno had passed the templates, which have no proxy |
| Then a pod-kill of the catalog | 503 for 15 min 24 s, until its pod got in | Each fix brought out the next check: the `LimitRange`, Kyverno (image by tag), the quota (sized without proxies) |
| A limit set with `helm --set` as a number | `istiod` kept the old one | It refuses numbers there, only in its log |
| The NetworkPolicies of the shop without a rule to `istiod`, then a pod-kill | 503 for 64.8 s, until the rule | The new pod got no certificate (`Init:1/2`); `frontend`'s proxy kept sending to the dead pod |
| The proxy's own token against the API server | 401 | It is for `istiod` (audience `istio-ca`), not for the API server |
| mTLS `STRICT` | The intruder without a proxy, refused at once; the one with a proxy, in | `STRICT` asks for a certificate, any of the mesh |
| A `DestinationRule` with `tls: DISABLE`, under `STRICT` | 503 for 48.5 s, 888 failed pages in 30 s | The client's proxy sent plain text, and the catalog refused it |
| The same, without `STRICT` (A and C) | Nothing; 2220 calls in plain text in 20 s | Plain text is accepted, and nobody sees it |
| The catalog's policy with the identities of another namespace | 403 for every page; no error in `frontend`'s count | A 403 is the client's fault to `frontend`: logged as a warning |
| An impostor with the label and ServiceAccount of `cartservice` | Read the carts | Every layer sees `cartservice` |

Five lessons come out of it:

1. **The proxy has to fit the rules it is checked against, and nothing says so until a pod is replaced.** A Deployment is accepted by its template, and its pods are refused one by one; the old pods keep serving. The outage comes with the next pod-kill or node failure, as with Pod Security Admission (fault 17). So the proxy's image, limits and place in the quota are set in the values of `istiod`, the same in the four scenarios, and each overlay is checked with a dry run of a bare pod, which goes through the injection.
2. **The mesh needs its control plane through the deny-all.** Without a way to `istiod`, the proxies keep their last config: a new pod never starts, and the others keep sending to pods that are gone. Nothing fails until something changes (fault 22).
3. **`STRICT` is about who has a certificate, not who it is.** It stops a client without a proxy; any pod of the namespace gets a proxy and a certificate. The identity check is the `AuthorizationPolicy`'s.
4. **A misconfiguration of the mesh fails differently in each scenario.** A `DestinationRule` that turns TLS off breaks B and D at once and quietly drops the encryption of A and C; an `AuthorizationPolicy` with the namespace of another overlay gives a 403 that the error counts don't see. A rule written once for the four scenarios, with nothing namespace-specific, avoids both.
5. **The layers cover each other, up to the one who creates pods.** Removing any one layer, the others still stop the intruder. But a pod with the right label and ServiceAccount passes all three: the boundary is RBAC on the namespace.

## Lateral movement, layer by layer

What reaches `redis-cart`, which has no password, under each combination of the three layers ([three intruders](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#three-intruders)): `redis-cli PING` with a limit of 5 s, from a pod of the namespace that no rule allows, with the proxy (ServiceAccount `default`) and without it.

| NetworkPolicy | `STRICT` | `AuthorizationPolicy` | Intruder with the proxy | Intruder without it |
|---|---|---|---|---|
| Yes | either | either | Reset after 1 s (its proxy gave up connecting) | No answer in 5 s |
| No | Yes | Yes | Closed at once (`AuthorizationPolicy`) | Reset at once (`STRICT`) |
| No | Yes | No | **Reads the carts** | Reset at once (`STRICT`) |
| No | No | Yes | Closed at once | Closed at once (no identity) |
| No | No | No | **Reads the carts** | **Reads the carts** |
| Impostor of `cartservice`, all three | | | **Reads the carts** | |

- **With the NetworkPolicy, nothing else is reached.** It is the first on the way, and it stops both. Its refusal looks different with a proxy: the proxy of the intruder gives up connecting after 1 s (`connectTimeout`) and resets its app, where a pod without one waits.
- **Without it, the `AuthorizationPolicy` stops both, and `STRICT` only one.** Plain text has no identity, so a policy that names its callers refuses it too.
- **The impostor passes the three.** It is the case where every layer works as designed: its label is the one the NetworkPolicy of `redis-cart` lets in, and `istiod` signs it a certificate of `cartservice` because it runs as that ServiceAccount. It took no more than permission to create a pod in the namespace. No ServiceAccount of the shop has it, and no pod of the shop has a token; the admin has it, the ReplicaSet controller, Argo CD in the campaign, and `istiod`, which may create Deployments in any namespace to deploy Gateways. `istiod` signs the certificates anyway: it is the root of trust of the mesh. A ready impostor would also get the share of calls the Service sends to it, and fail them; this one stays out of the Service by never being ready.

## What it costs

**At run time** (H1, that the security of B and D doesn't make the latency or the consumption relevantly worse). The shop at 20 page loads a second, one replica per service, without the CPU limits of the apps (they would mix in the throttling of fault 7), with and without `STRICT` and the `AuthorizationPolicy`: the same pods in both, since both go in and out with no restart. Four rounds, alternating, each with 3 min of the watch and 1 min of CPU and memory:

| Two rounds each | Mesh alone (A) | Mesh with `STRICT` and `AuthorizationPolicy` |
|---|---|---|
| Median page (p50 of the watch, median of 18 windows of 10 s) | 31 ms, 30 ms | 31.5 ms, 31 ms |
| Slowest pages (p95, the same) | 39 ms, 37 ms | 40.5 ms, 37 ms |
| CPU of the namespace (apps, watch and load included, + proxies) | 436m + 525m; 419m + 523m | 421m + 537m; 409m + 523m |
| Memory of the proxies | 425 MiB, 425 MiB | 423 MiB, 422 MiB |

- **Nothing beyond the noise.** The median within 1.5 ms, the slowest pages within the spread of the rounds themselves (34 to 51 ms across windows), the CPU within 3 %, in either direction. As expected: in A the traffic between proxies was already encrypted; `STRICT` only refuses what has no certificate, and an `AuthorizationPolicy` is a comparison of the caller's identity with a short list.
- **So whatever H1 finds between A and B in the campaign won't come from the security of the mesh.** It costs nothing measurable here; the limits and their throttling are measured apart (fault 7), with the requests of Task 8.

**At admission** (H4b, that the admission of the new pod slows down the recovery of B and D). The pod-kill of E2 on `productcatalogservice`, a pod picked at random, with the watch and the load meanwhile:

| Scenario | New pod in the API | Creation (`POST`) | Of which: injection / Kyverno / quota | Pod ready | The user |
|---|---|---|---|---|---|
| A, mesh alone, 5 kills | +267-282 ms | 27-55 ms, median 45 | 17-21 ms / — / — | 3.8-4.4 s | 503 for 3.5-4.3 s (5 of 5) |
| B, mesh and security, 5 kills | +277-323 ms | 44-119 ms, median 67 | 19-26 ms / 5-7 ms, 61 ms the first time / under 1 ms | 3.3-4.6 s | 503 for 3.0-4.5 s (5 of 5) |
| D, also two replicas and the circuit breaker, 3 kills | +277-303 ms | 53-59 ms | 19-35 ms / 4-7 ms / under 1 ms | 3.2-4.7 s | Nothing (3 of 3); the load lost one page in 2 of 3, a call in flight to the dead pod cut at the deadline of 1 s |

- **The mesh brings a step of its own to the admission, in the four scenarios:** the injection of the proxy, ~20 ms per pod, more than any check of the security factor. Since it is the same in A and B, it isn't an effect of security, but it adds to every recovery.
- **Security added ~20 ms to the creation** (medians 45 to 67 ms), as without the mesh (17 to 28 ms in the [security note](security.md)). Kyverno took ~5 ms of it, 61 ms on its first call after a while; the quota took under 1 ms here, against 8-30 ms in the security block. The steps add up to less than the difference, and one creation differs from the next by tens of milliseconds: what is clear is the order of magnitude.
- **The user saw no difference.** The new pod is ready after the proxy and then the app have started, ~3-4.5 s, of which the admission is a hundredth. With one replica the outage was 3-4.5 s in both scenarios, a bit longer than the 2.8-3.5 s of the [mesh note](mesh.md), in A and B alike; with two, nothing.
- **For the campaign,** as decided in the security block: H4b with the metrics of the API server, now with the webhook of the injection apart (`namespace.sidecar-injector.istio.io`), equal in the four scenarios, and Kyverno's and the quota's on top in B and D.

## How it is measured

- **What refused a pod:** the `FailedCreate` events of the ReplicaSet, and a dry run of a bare pod (`kubectl apply --dry-run=server -l app=intruder -f isolation/e3-intruder.yaml`), which goes through the injection and the whole admission. Whether `istiod` took a change of its values: `update error` in its log.
- **How a connection came in:** `istio_requests_total` and `istio_tcp_connections_opened_total` of the proxy that is called, `reporter="destination"`, with `connection_security_policy` (`mutual_tls` or `none`) and `source_principal`. The nodes of kind have no packet capture, and the monitor of Cilium shows no payload.
- **What an `AuthorizationPolicy` refused:** `rbac.allowed` and `rbac.denied` of each inbound port in the proxy's stats (kept by default), `RBAC: access denied` in the logs of the caller, and the policy as the proxy got it in `config_dump` (`principal_name`).
- **Which layer stopped an intruder:** the way it was refused ([`kind/README.md`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#three-intruders)), the drops of Cilium for the NetworkPolicy, `rbac.denied` for the `AuthorizationPolicy`.
- **The throttling of a proxy:** cAdvisor, `container_cpu_cfs_throttled_periods_total` of the `istio-proxy` container, two readings a minute apart.
- **What it costs:** as in the [mesh note](mesh.md) for the latency and the CPU; for the admission, the API server's histograms, as in the [security note](security.md), with the webhook of the injection (`namespace.sidecar-injector.istio.io`) next to Kyverno's.

## What it means for the experiment

**Decided:**

- **The proxy's image by digest, and its limits within the `LimitRange`, the same in the four scenarios** (decided), in the values of `istiod` ([`istiod-values.yaml`](../../values/istiod-values.yaml)): the multi-arch index of `proxyv2:1.32.0`, for the proxy and its init container (from ACR in AKS, Task 10), and limits of 1 CPU and 256 MiB, as strings. The CPU limit is the maximum the `LimitRange` allows: at 20 page loads a second, `frontend`'s proxy used ~220m and was never throttled with it, rarely with 500m (2 of 657 periods), and in a third of the periods with 250m, which doubled its slowest pages. The rate of the campaign will be higher. The limit also sets the proxy's worker threads, one here. 256 MiB is five times what a proxy used.
- **The quota counts a proxy in each pod** (decided): [`quota-shop.yaml`](../../kustomize/components/security/quota-shop.yaml), for the 36 pods of D with room for a rollout and the test pods, 5 CPU and 6 GiB requested, 45 CPU and 16 GiB of limits. The proxies are most of the CPU limits (36 of 45): far above the CPU of the nodes, as limits may be; what each pod reserves is in its requests. Task 8 sizes it again with the requests of the campaign.
- **Every pod reaches `istiod` under the deny-all** (decided): `allow-istiod` in [`netpol-shop.yaml`](../../kustomize/components/security/netpol-shop.yaml), harmless without the mesh. Nothing else of the mesh needs a rule, until Prometheus scrapes the proxies (15090, Task 14).
- **mTLS `STRICT` per namespace** (decided): a `PeerAuthentication` named `default` in the namespaces of B and D ([`mtls-strict.yaml`](../../kustomize/components/security/mtls-strict.yaml)), never in `istio-system`, where it would cover A and C too. The probes, k6, the watch and the e2e Job kept working under it, all with a proxy.
- **Deny by default, and each service open to its callers by ServiceAccount** (decided), in [`authz-shop.yaml`](../../kustomize/components/security/authz-shop.yaml), the graph of the NetworkPolicies: one policy with no rules for the whole namespace, and one `ALLOW` per service. The callers by the short name of their ServiceAccount, which the proxy reads in the namespace of the policy, so the same file works in every overlay and kustomize never rewrites an identity (fault 24). `redis-cart`, which speaks TCP, the same way: only `cartservice`.
- **`frontend` lets in any identity of the mesh** (decided). It is the door of the shop, as its NetworkPolicy lets in anyone on 8082: the Gateway brings the whole internet, and k6, in its own namespace in the campaign, comes in with its own identity. Listing them by namespace would add nothing. What `STRICT` does ask of them is a proxy ([the design](../experiment.md#method)).
- **No `DestinationRule` sets `tls`** (decided), as no `VirtualService` sets `retries`: mTLS is the mesh's choice, and `STRICT` the factor's (fault 23).
- **The test of H2 (that the security stops lateral movement) is the intruder against `redis-cart`, with and without the proxy** ([`e3-intruder.yaml`](../../isolation/e3-intruder.yaml)): in B and D, each one is stopped by two layers. The impostor goes to the limitations: what stops it is RBAC and trust in whoever deploys.

**Pending, on what doesn't exist yet:**

- **Task 14:** the NetworkPolicy rule for Prometheus into port 15090 of every proxy, done (`allow-prometheus`, fault 33; [observability note](observability.md)); `rbac.denied` and `connection_security_policy` of `istio_requests_total` were candidates for the custom metrics of H2, which stays the result of the intruder test (ADR 0002-0004 chose three others).
- **Task 10:** the Gateway into `frontend` under `STRICT` (it needs a proxy), the proxy's image from our registry, and `verifyImages` over it (done in Task 10).
- **Task 8:** the four overlays checked with a dry run of a bare pod in each namespace, which goes through the injection and the whole admission.
- **AKS:** the CPU limit of the proxy at the rate of the campaign, with the throttling of `frontend`'s.
