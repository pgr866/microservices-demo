# Network

The fourth block of Task 4: how a request of `frontend` reaches a pod (Services, EndpointSlices and Cilium without kube-proxy), DNS with CoreDNS, and NetworkPolicies. Everything was done by hand with `kubectl` on the kind cluster, with the watch pod and no background load, using the files of [`kind/lab/`](https://github.com/pgr866/microservices-demo/tree/e6da8edb/kind/lab). The faults provoked are in the [fault catalog](../fault-catalog.md) (12 and 13), with their commands and signals. This note keeps the model, the measurements side by side, and what they mean for the experiment.

## What it is

**Service, ClusterIP, EndpointSlice.** A Service is a fixed virtual IP, the ClusterIP, in front of the pods its selector matches: `cartservice` is `10.96.136.193:7070` whatever pod serves it. Its EndpointSlices list the IPs of those pods and whether each one is ready; the control plane updates them when a pod gets ready or goes, and that is all the readiness probe changes (workloads block). No process listens on a ClusterIP: something has to translate it to a pod IP on the way.

**Cilium instead of kube-proxy.** There are no rules of kube-proxy on the nodes (`iptables-save | grep -c KUBE-SVC` gives 0). The agent of Cilium on each node holds every Service with its backends in eBPF maps (`cilium-dbg service list`: `10.96.136.193:7070/TCP ClusterIP 1 => 10.244.1.251:7070/TCP (active)`), the same on every node, and translates the ClusterIP of a new connection to one backend, which keeps it for its whole life. Where it translates depends on [`cilium-values.yaml`](../../values/kind/cilium-values.yaml) (`socketLB.hostNamespaceOnly`), and it shows in the sockets:

| Who connects to `cartservice` | The other end of its socket |
|---|---|
| `frontend`, a pod | `10.96.136.193:7070`, the ClusterIP: Cilium translates each packet on the way out of the pod |
| A process on the node | `10.244.1.251:7070`, the pod: Cilium translated it at `connect()` |
| `cartservice` sees the connection of `frontend` coming from | `10.244.1.73:51048`, the pod IP of `frontend` |

The first row is what the Istio sidecar needs: it intercepts the connection inside the pod, and only sees which Service it was for if the ClusterIP is still there.

**Headless Service.** With `clusterIP: None` ([`headless.yaml`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/lab/headless.yaml)) there is no virtual IP and no one balances in between: the DNS answers with the IP of each ready pod (`10.244.1.23` and `10.244.2.228` for two replicas of the catalog, against `10.96.248.143` for the normal Service), and the client chooses. No service of the shop uses one.

**One connection per service.** `frontend` opens one gRPC connection per service, to its ClusterIP (`ss` in its network namespace: one connection to the ClusterIP of each service it had called), and sends every call over it. Cilium chooses a backend only when a connection opens, so a second replica of the catalog got no connection from `frontend` in a minute of traffic, and no call (fault 14).

**DNS.** Each pod gets `nameserver 10.96.0.10`, the ClusterIP of the `kube-dns` Service in front of CoreDNS, and the search list `boutique.svc.cluster.local svc.cluster.local cluster.local`: a short name (`cartservice`) is tried first in the pod's own namespace, and `cartservice.boutique` reaches it from another one. CoreDNS answers from the Services, with a TTL of 30 s. A client only asks when it opens a connection: grpc-go asks at its first call and when it reconnects, and if the DNS fails then, it keeps the address it already had. k6 keeps each answer 5 minutes.

**NetworkPolicy.** A NetworkPolicy selects pods and lists what may come in (`ingress`) and go out (`egress`) of them, by pod labels, namespaces and ports; Cilium enforces it on each node. A pod no policy selects accepts everything; once one selects it for a direction, only what some policy allows passes in that direction. Policies only add: none can take back what another allows. A deny-all selects every pod with no rule ([`netpol-deny-all.yaml`](../../kustomize/components/security/netpol-deny-all.yaml)), and the shop then needs two rules per call, the way out of the caller and the way into the callee, plus DNS for every pod ([`netpol-shop.yaml`](../../kustomize/components/security/netpol-shop.yaml), from the `*_ADDR` variables of the manifests). The ports are those of the pods (`targetPort`), since Cilium translates the ClusterIP before it checks a policy. What a policy doesn't allow is dropped without an answer. The traffic of the node to its own pods always passes: the kubelet's probes too.

## How it fails

What the user (the [`watch`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#watch-the-shop) pod, pointed at the ClusterIP of `frontend` in the DNS faults, as a user from outside who never asks CoreDNS) saw in each case:

| Event | The user saw | Why |
|---|---|---|
| CoreDNS at 0, the shop running | Nothing | `frontend` already had its connections and their addresses |
| The same, and the catalog pod deleted | 503 for 2.7 s, as with the DNS up | `frontend` reconnected to the ClusterIP it kept |
| The same, and `frontend` deleted | 503 on every page | A new pod has no address: every lookup refused at once |
| CoreDNS back | 503 for 11.6 s more | `frontend` asks the DNS again at growing intervals |
| No policies | An intruder pod read every cart in Redis | Nothing stops it |
| Deny-all and the shop's rules, applied to the running shop | Nothing; the e2e Job green; the intruder kept out, from the namespace and from another | |
| Deny-all alone | No answer at once, also on open connections; ~5 s of errors after the rules came back | Every packet dropped; `cartservice` lost its Redis connection |
| DNS rule forgotten, the shop running | Nothing | No one needed a lookup |
| The same, and `frontend` deleted | 504 for 25.5 s, then 503; 6.5 s more once the rule was back | Each lookup waited for an answer that never came |
| The port of the Service (80) instead of the pod's (8082) in the rule of `frontend` | No answer at once, for as long as it lasted | The packets reach `frontend` on 8082 |
| The rule of the catalog forgotten | 504 on every page, at the 5 s deadline; served at once once back | The connection stays open while its packets are dropped |
| Two replicas of the catalog, the one `frontend` used closed ([`netpol-gray.yaml`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/lab/netpol-gray.yaml)) | 504 and 503 for 119 s, until `frontend` reconnected to the other one | The closed pod stayed `Ready` and in the Service |
| The same with the shop's rules in place | Nothing | The gray policy takes nothing away |
| The same with a Cilium deny ([`cnp-gray.yaml`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/lab/cnp-gray.yaml)) | 504 at once, the pod `Ready` | A deny wins over any allow |

Four lessons come out of it:

1. **The phone book is only needed to dial.** A ClusterIP doesn't change when its pods do, so a client that already has it reconnects without the DNS. A DNS failure shows on the next new client (a new pod, a restart, a scale-up), and lasts longer than the failure: the client's own wait between lookups, like the reconnect backoff of fault 4.
2. **A NetworkPolicy answers with silence.** Without an answer, the caller waits for its deadline: 504 at 5 s, or no answer at all, where a missing pod gives 503 at once (fault 4). That difference is the first hint; `cilium-dbg monitor --type drop` names both ends and the port.
3. **A policy mistake can sleep for days.** A forgotten DNS rule changed nothing until a pod started; a missing rule for a call that only `checkoutservice` makes would only show on a purchase, which the watch never makes. The e2e Job after each change, and a restart of the pods under the new policies, catch what the watch doesn't.
4. **Policies apply at once, to open connections too.** The deny-all and its rules go together, in one apply.

## How it is measured

- **What the user sees:** the `watch` pod, through the ClusterIP of `frontend` when the DNS is the fault ([`kind/README.md`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#watch-the-shop)).
- **A Service:** `kubectl get svc`, `kubectl get endpointslices -l kubernetes.io/service-name=<service>`, and its backends in the agent of the client's node (`cilium-dbg service list`).
- **Who talks to whom:** `ss` in the network namespace of a pod, from its node ([`kind/README.md`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#a-pods-connections)).
- **DNS:** `/etc/resolv.conf` of a pod, `nslookup` from the `intruder` of [`e3-intruder.yaml`](../../isolation/e3-intruder.yaml), and the errors of `frontend` (`dns: A record lookup error`, `connection refused` with CoreDNS down, `i/o timeout` when a policy drops it).
- **What a policy drops:** `cilium-dbg monitor --type drop` on the node, `cilium_drop_count_total` by direction and reason (no namespace), `kubectl describe netpol` ([`kind/README.md`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#what-a-networkpolicy-drops)).
- **Lateral movement:** `redis-cli --scan` from the intruder pod: carts listed or a timeout.
- **Probes:** `prober_probe_total` of the kubelet of the node, by result.

## What it means for the experiment

- **H2 by hand:** without policies an unauthorized pod reads the carts; with the deny-all and the shop's rules it doesn't, from the namespace or from another, while the shop and the e2e Job work. [`netpol-shop.yaml`](../../kustomize/components/security/netpol-shop.yaml) is the starting point of the NetworkPolicies of the security component (Task 8), which add the traffic of the mesh, of k6 and of the Gateway.
- **The ports of the pods, not those of the Services.** A rule with the port of the Service blocks without an error: `frontend` is 8082, not 80; `emailservice`, 8080, whatever its Service publishes in `kustomize/base`.
- **A gray failure stays `Ready`.** A policy that closes a pod to its callers leaves the kubelet's probes alone, so Kubernetes never takes it out of the Service. Without the mesh, with two replicas, the user got errors for 2 min until `frontend` happened to reconnect to the other one: the case of the circuit breaker (fault 15, E2b).
- **A drop is a wait, not an error.** Through a policy, a closed pod never refuses: `frontend` waited for its deadline. If the fault of E2b also drops (a partition), Envoy only counts it if it gives up before `frontend` does: settled in the mesh block, with deadlines of the proxy shorter than that of `frontend` ([mesh.md](mesh.md)); Chaos Mesh's partition does drop ([chaos.md](chaos.md)).
- **In B and D a NetworkPolicy can't close one replica,** since the rules of the security component already let it in. A hand gray failure there takes a Cilium deny; E2b uses Chaos Mesh, which doesn't depend on policies.
- **CoreDNS isn't part of the campaign,** but its two replicas on one node are one point of failure for every new lookup in the cluster. In kind they shared a node since the cluster was created, and may again in a new one: nothing spreads them since 2026-12-22 (a local cluster can live with it). Where they go in AKS, and whether the DNS rule of the policies matches its CoreDNS, is to be checked in the first Azure session (AGENTS.md, Task 7).
- **The two recovery times part again.** After the DNS came back, the user waited 6.5 to 11.6 s more, as after a pod came back in fault 4.
