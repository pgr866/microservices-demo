# 0026. The public entrance is a Gateway of Istio in front of the scenario that plays production, C; and TLS ends there

- Status: Accepted; production is a scenario of its own, and not C, since [0040](0040-production-is-a-scenario-of-its-own.md); it is none by default since [0029](0029-the-cd-with-the-cluster.md), and in AKS the entrance is only there with one, probed by TCP, since [0030](0030-the-staging-and-the-way-into-the-cluster.md)
- Date: 2026-12-06

## Context

The shop needs an entrance from the internet, with TLS, for the CD to have a production (Task 10). Nothing of the experiment comes in through it: k6 calls `frontend` inside the cluster, by its Service, by plain HTTP ([ADR 0008](0008-scenarios-deployed-on-request.md) and [the design](../experiment.md)). In AKS there is one free name, `<label>.<region>.cloudapp.azure.com`, for one address. And in B and D `frontend` only lets in what comes through the mesh, with mTLS `STRICT`.

AGENTS.md said a controller such as Envoy Gateway. Two things had to be decided by the author: which program is the entrance, and which scenario it shows. And two more followed: how `frontend` knows that a request came over TLS, to make its cookies `Secure` and send HSTS, and what the entrance does while that scenario isn't up.

## Decision

**The entrance is a Gateway of Istio** (decided by the author): istiod makes, for a Gateway of Gateway API, a Deployment and a Service with one more proxy, of the same image and version as the mesh. It has an identity of the mesh, so it reaches the `frontend` of B and D with `STRICT` and the rules by identity as they are. Nothing new runs but that proxy and cert-manager. Envoy Gateway would have been a controller more and a proxy of its own, outside the mesh: `STRICT` would have refused it, unless it got the proxy of Istio too, two proxies in a row.

**It shows the scenario that plays production, C by default** (decided by the author): resilience without security, two replicas and the circuit breaker, and it reserves almost nothing, so it fits next to the staging in D ([ADR 0017](0017-three-machines-in-aks.md)). It is a value of the session (`argocd/scenario.py production <scenario>`), and **none in the campaign**: what comes from the internet, bots included, doesn't reach what is measured. Each scenario lets the entrance reach its `frontend` from another namespace (a `ReferenceGrant`, with no pod and no traffic of its own).

**The certificate, from cert-manager,** made from the Gateway itself: in kind, by a test authority of its own; in AKS, by Let's Encrypt, which checks the name through the entrance itself (HTTP-01). By plain HTTP, the entrance only sends to HTTPS.

**`frontend` makes its cookies `Secure` and sends HSTS only when the request came over TLS,** as the entrance says in `X-Forwarded-Proto`, written over whatever the client sent. Seen in kind before deciding: inside the mesh the caller's proxy says `http`, so k6 keeps getting cookies that it sends back by plain HTTP, and the experiment doesn't change.

**The entrance is healthy once its Gateway accepts its route,** whether or not the scenario that it shows is up: with the check that Argo CD brings, it was ill until the scenario was deployed, and the session, which waits for it, never ended. Where it sends, in its message.

**In kind it has no address of outside** (a ClusterIP: a LoadBalancer would never get one, and Argo CD would wait for it, fault 43). In AKS, a LoadBalancer with its own public address and the free name. That, the issuer and the name are what the value `aks` changes.

## Consequences

- **What it costs in AKS,** on the machine of the tools: 20m for the proxy and 30m for cert-manager, of the 191m that were left; 141m remain.
- **A session takes longer to start:** ~4 min in kind instead of ~2, with cert-manager and the entrance.
- **The name of the entrance is in the public logs of every certificate** that Let's Encrypt signs: the label and the region, nothing of the account.
- **HSTS for a year, for that name only:** a browser that has seen it won't take it by plain HTTP for a year, also from a session in which the label belongs to somebody else.
- **The rule of health of a route is ours:** a route that Argo CD gives as healthy may be sending nowhere; it says so in its message.
- **Not tried in AKS until the second session:** the public address, the free name, and Let's Encrypt answered through the entrance.
