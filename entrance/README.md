# The public entrance

The door of the shop from the internet, with TLS: one Gateway of Gateway API, which Istio turns into a proxy more, in front of the `frontend` of the scenario that plays production ([ADR 0026](../docs/adr/0026-the-public-entrance.md)). Nothing of the experiment comes in through it: k6 calls `frontend` inside the cluster. Argo CD installs it in a session, after istiod and cert-manager ([`argocd/`](../argocd/README.md)).

| File | What it holds |
|---|---|
| [`templates/gateway.yaml`](templates/gateway.yaml) | The Gateway: by HTTP and by HTTPS, for one name, with the certificate that cert-manager makes from it |
| [`templates/routes.yaml`](templates/routes.yaml) | By HTTPS, to the `frontend` of the scenario of `production`, if there is one; by HTTP, to the same address by HTTPS |
| [`templates/certificates.yaml`](templates/certificates.yaml) | Who signs the certificate: a test authority of its own in kind, Let's Encrypt in AKS |
| [`values.yaml`](values.yaml) | The scenario that plays production, whether it is AKS, and the server of Let's Encrypt |

## How it works

**istiod sees the Gateway and makes a Deployment and a Service for it,** `shop-istio`, with a proxy of the same image and version as those of the mesh. Its identity in the mesh is its ServiceAccount, so it reaches the `frontend` of B and D with mTLS `STRICT` and the rules by identity: `frontend` lets in any identity of the mesh, and its NetworkPolicy anybody.

**It ends the TLS, and tells `frontend` so** in `X-Forwarded-Proto: https`, written over whatever the client sent. Only then does `frontend` make its cookies `Secure` and send HSTS ([`src/frontend`](../src/frontend/README.md#behind-tls)).

**Each scenario lets it reach its `frontend`** from the namespace `entrance` (a `ReferenceGrant`, [`kustomize/components/entrance`](../kustomize/components/entrance)): Gateway API only follows a route to another namespace if that one says so.

**With no scenario of production,** the default and the campaign's ([ADR 0029](../docs/adr/0029-the-cd-with-the-cluster.md)), there is no route by HTTPS: what comes from the internet reaches nothing. In AKS there isn't even an entrance: no Gateway, no public address and no certificate asked for ([ADR 0030](../docs/adr/0030-the-staging-and-the-way-into-the-cluster.md)). `python3 argocd/scenario.py production boutique-c` puts one.

## In kind

No address of outside: the Service is a ClusterIP, and the certificate is signed by a test authority of its own, which no browser believes. To try it, from a pod of the cluster, with the authority:

```sh
python3 argocd/scenario.py production boutique-d
kubectl get secret shop-tls -n entrance -o jsonpath='{.data.ca\.crt}' | base64 -d > /tmp/test-authority.crt
kubectl port-forward -n entrance svc/shop-istio 8443:443 &
curl -sD - -o /dev/null --cacert /tmp/test-authority.crt --resolve boutique.test:8443:127.0.0.1 https://boutique.test:8443/
```

It says `HTTP/2 200`, with `strict-transport-security` and the cookie `Secure`; without `--cacert`, curl refuses the certificate. By plain HTTP, on its port 80, a 301 to the same address by HTTPS (through a port-forward the redirection keeps the port of the forward, so it is better seen from a pod).

The test of the shop goes through it too: `smoke.js` with `BASE_URL=https://boutique.test` expects `Secure` and HSTS, and their absence by plain HTTP. Tried in D, with all its security: 30 checks of 30.

## In AKS

`aks=true`, which Terraform gives, and a scenario of production: a LoadBalancer with its own public address, the free name `<label>.<region>.cloudapp.azure.com` on it, and a certificate of Let's Encrypt, which checks the name by asking for a file through the entrance itself, on its port 80. To be tried in the second session (`python3 azure/check.py aks entrance`).

**The balancer of Azure probes its two ports by TCP.** By default it would probe them as istiod marks them, `http` and `https`, with a GET of `/` that has to answer 200 (seen in the Service that istiod makes in kind, and in [the documentation of the cloud provider of Azure](https://cloud-provider-azure.sigs.k8s.io/topics/loadbalancer/)). The entrance answers 301 by HTTP, and by HTTPS only to whoever says its name: Azure would take it for down, and let nothing in. Two annotations on the Service, which istiod copies from the Gateway; the CI looks that every port has its own.

**Let's Encrypt gives 50 certificates a week to each registered domain,** and the free names of Azure aren't on the list that says which are: unless it has an exception for them, they all count as `azure.com`, with everybody's. If it refuses one for that, `azure.letsEncrypt` goes to its staging server, which checks the name in the same way and has room, though no browser believes what it signs. A push.
