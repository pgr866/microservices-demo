# The security factor

*[Español](README.es.md)*

Everything that sets B apart from A, and D apart from C. It puts to the test **H1** (it doesn't make the shop slower or more expensive), **H2** (it stops the intruder), **H3** (it protects from the noisy neighbor) and **H4b** (how much longer it makes the recovery).

| File | What it is |
|---|---|
| [`kustomization.yaml`](kustomization.yaml) | Joins the others, and labels the namespace for Pod Security and Kyverno |
| [`pod-security.yaml`](pod-security.yaml) | The pod without a token of the API server, and with fewer system calls (seccomp) |
| [`resources.yaml`](resources.yaml) | How much CPU and memory each service reserves and may use |
| [`quota-shop.yaml`](quota-shop.yaml) | What a container gets if it doesn't say it, and the most that the whole namespace may ask for |
| [`netpol-deny-all.yaml`](netpol-deny-all.yaml) | Closes the network: nobody talks to anybody |
| [`netpol-shop.yaml`](netpol-shop.yaml) | Opens who may call whom, and on which port |
| [`mtls-strict.yaml`](mtls-strict.yaml) | Refuses any call without a certificate of the mesh |
| [`authz-shop.yaml`](authz-shop.yaml) | Who may call each service, by the identity of its certificate and not by its IP |

The policies of Kyverno are for the whole cluster, and are apart: [`policies/`](../../policies/README.md).

The commands below are for scenario D (`python3 argocd/scenario.py up boutique-d`); in B they are the same. Those with `--dry-run=server` only ask the API server, and create nothing.

## The resources

- **Request (what is reserved):** what the container asks for. It is used by the **scheduler**, to look for room on a node (it doesn't look at the real use), and by the **kernel**, to share out the CPU when it runs short: whoever reserves twice as much gets twice as much.
- **Limit (the ceiling):**
  - **Of CPU:** a quota of time in each period of 100 ms (500m are 50 ms). Whoever uses it up is stopped until the next one: that is **throttling**. It gives no errors or logs, only slower pages.
  - **Of memory:** if it is exceeded, the kernel kills the process (`OOMKilled`).
- **Measured in AKS** at one and a half times the rate of the campaign ([ADR 0043](../../../docs/adr/0043-the-rate-and-the-limits-of-the-campaign.md)): each service reserves what it uses, and the limit leaves room for the peaks. **A limit that is too low would look like the cost of the security** (fault 58). With these, no container is stopped for more than 1 % of the time.
- **LimitRange:** fills in what a container doesn't say (it reserves 100m and 64 MiB; limit 200m and 128 MiB) and refuses one that asks for more than the maximum (1 CPU and 1 GiB). It is what puts a limit on the noisy neighbor.
- **ResourceQuota:** the ceiling of the whole namespace. It leaves room for one more pod per Deployment and for the proxies of Istio. With a quota that just fits, a new pod would wait for the old one to finish, and the recovery would measure that (fault 6). It is the same in B and D.
- **QoS class:** Kubernetes sets it from the requests and limits, and it says who is thrown out first if a node runs out of memory: first `BestEffort` (nothing set), then `Burstable`, and last `Guaranteed` (request equal to limit in everything). Here every pod is `Burstable`, also in A and C, because the proxy does declare its own. Only A0 is `BestEffort`.

```sh
kubectl describe quota shop -n boutique-d          # what is used and the maximum
kubectl describe limitrange shop -n boutique-d
kubectl get pods -n boutique-d -o custom-columns=POD:.metadata.name,QOS:.status.qosClass
```

The throttling can be seen in Grafana, in the panel *Periods throttled by the CPU limit* of [Scenario](../../../observability/README.md#grafana).

## What a pod goes through to get in

Every request to the API server goes through three phases:

1. **Authentication,** who you are: a certificate or Entra ID for people, and the **ServiceAccount** for pods.
2. **Authorization (RBAC),** what you may do. **It denies everything by default.** A Role gives permissions and a RoleBinding assigns them. The services of the shop have none, and in B and D the pod doesn't even carry its token (`automountServiceAccountToken: false`): in a compromised pod, it would give whatever its RBAC allowed.
3. **Admission,** whether the object is accepted. With a pod, in this order:
   1. the **LimitRange** sets its default values;
   2. **Istio** adds the proxy to it, which from here on is checked as one more container;
   3. **Pod Security** checks that it meets the `restricted` level;
   4. **Kyverno** checks [its policies](../../policies/README.md);
   5. the **ResourceQuota** takes it off the quota.

**Pod Security Admission (PSA)** is the control built into Kubernetes. It is turned on with labels on the namespace and has three levels: `privileged`, `baseline` and `restricted`, the strictest. Here it is `restricted`, pinned to version `v1.36` so that the rules don't change by themselves. The base already meets almost all of it; only **seccomp** is missing (`RuntimeDefault`), which filters the system calls.

```sh
kubectl run test --image=nginx -n boutique-d --dry-run=server                  # PSA refuses it, and says the four reasons
kubectl create deployment test --image=nginx -n boutique-d --dry-run=server    # PSA only warns; the one that refuses is Kyverno
kubectl auth can-i create pods -n boutique-d --as=system:serviceaccount:boutique-d:frontend      # no
```

The second one shows a detail that misleads: **PSA only refuses pods.** A Deployment that doesn't comply is created with a warning, and it is its ReplicaSet that can't create the pods afterwards.

## The three layers of the network

Three filters in a row between pods that are already inside. In A and C there is none: any pod reads the carts in Redis, which has no password.

| | NetworkPolicy | mTLS `STRICT` | AuthorizationPolicy |
|---|---|---|---|
| **What it checks** | The labels of the pod and the port of the container | That the caller has a certificate of the mesh | Which identity that certificate has |
| **Who applies it** | Cilium, on the node | The proxy of the destination | The proxy of the destination |
| **What whoever doesn't pass sees** | Silence: the packets are dropped, and the deadline ends | The connection is cut at once | A 403, or the connection closed |

- **NetworkPolicy.** Without any, a pod accepts everything. Here it starts from **everything blocked** and each call is opened **on both sides**, the way out of the caller and the way in of the one that answers: the rules only add permissions. Three details that fail in silence:
  - the port is that of the container, not that of the Service (fault 13);
  - DNS, istiod and Prometheus have to be opened too, or the pod doesn't start or the queries come out empty (faults 22 and 33);
  - `namespaceSelector` and `podSelector` under the same dash mean «and»; under separate dashes, «or».
- **mTLS `STRICT`.** Between two proxies the traffic is already encrypted in the 4 scenarios. `STRICT` adds **refusing** whoever talks without encryption. The certificate is signed by istiod and carries the identity of the pod (`spiffe://cluster.local/ns/<namespace>/sa/<name>`).
- **AuthorizationPolicy.** It starts from denying everything and opens each service only to those that call it, by the short name of their ServiceAccount, so that the same file works in B and in D.

**Check it:** the email service has no reason to talk to Redis. In D the NetworkPolicy drops its packets, its proxy gives up after a second and cuts the connection (`Connection reset by peer`). The same command in `boutique-a` answers `+PONG`:

```sh
kubectl exec -n boutique-d deploy/emailservice -c server -- python3 -c 'import socket; s=socket.create_connection(("redis-cart",6379),5); s.sendall(b"PING\r\n"); print(s.recv(20))'
kubectl get networkpolicy,peerauthentication,authorizationpolicy -n boutique-d
```

The experiment measures it with an intruder ([`isolation/`](../../../isolation/README.md)).

### How far it reaches

- **An intruder without a proxy** is stopped by the three layers, each one on its own.
- **An intruder with a proxy** (with the ServiceAccount `default`) passes `STRICT`, because it has a valid certificate, but the other two stop it.
- **The real limit, the impostor:** a pod created with the label and the ServiceAccount of `cartservice` passes all three and reads Redis. **The real boundary is RBAC:** who can create pods in the namespace.

How each thing was tested, in the notes of [the resources](../../../docs/notes/resources.md), [the network](../../../docs/notes/network.md), [the security](../../../docs/notes/security.md) and [the mesh with it](../../../docs/notes/mesh-security.md).
