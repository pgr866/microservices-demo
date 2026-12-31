# The public entrance

*[Español](README.es.md)*

The door of the shop from the internet, over HTTPS. It shows [production](../argocd/README.md#production), and is only there when production is ([ADR 0026](../docs/adr/0026-the-public-entrance.md) and [0040](../docs/adr/0040-production-is-a-scenario-of-its-own.md)). Nothing of the experiment goes through it: the campaign has no production, and k6 calls `frontend` inside the cluster.

| File | What it is |
|---|---|
| [`templates/gateway.yaml`](templates/gateway.yaml) | The door: a proxy of Istio that listens over HTTP and over HTTPS |
| [`templates/routes.yaml`](templates/routes.yaml) | Where each request goes |
| [`templates/certificates.yaml`](templates/certificates.yaml) | Who signs the certificate |
| [`values.yaml`](values.yaml) | The name, and the server of Let's Encrypt |

## How it works

- **Gateway API:** the standard of Kubernetes for the way in from outside. A **Gateway** is the door (ports, name and certificate), and an **HTTPRoute** says which Service each request goes to.
- **It is a Gateway of Istio:** its proxy has an identity of the mesh, so it reaches `frontend` with all the security of production on (`STRICT` and the rules by identity).
- **cert-manager:** the program that asks for the certificates and renews them. In kind it uses a test authority of its own, and in AKS, [Let's Encrypt](https://letsencrypt.org), which is free and which every browser trusts.
- **Over HTTP there is only a redirect to HTTPS.**

## How a request gets to the shop

1. It arrives at the door. If it comes over HTTP, it is sent to HTTPS.
2. The door ends the HTTPS, with the certificate that cert-manager gets and renews, and tells `frontend` that the request came over HTTPS. Only then does `frontend` mark its cookies as `Secure` ([`src/frontend`](../src/frontend/README.md#behind-tls)).
3. It goes to the `frontend` of production, which says that it lets the door in ([`reference-grant.yaml`](../kustomize/overlays/production/reference-grant.yaml)).

**Why `Secure` and HSTS only over HTTPS:** the browser only sends a `Secure` cookie back over HTTPS, and HSTS makes it always use HTTPS. k6 calls the shop over HTTP inside the cluster: with both always on, it would lose its session on every page.

## In kind

It has no address from outside, and its certificate is a test one that no browser trusts. To see the shop of production in the browser, [its `frontend`](../argocd/README.md#production) is enough; to try the door, with [production up](../argocd/README.md#production):

```sh
kubectl get gateway,httproute,certificate -n entrance      # the door, its routes and whether it has a certificate
kubectl get secret shop-tls -n entrance -o jsonpath='{.data.ca\.crt}' | base64 -d > /tmp/test-authority.crt
kubectl port-forward -n entrance svc/shop-istio 8443:443 &
curl -sD - -o /dev/null --cacert /tmp/test-authority.crt --resolve boutique.test:8443:127.0.0.1 https://boutique.test:8443/
```

It has to say `HTTP/2 200`, with `strict-transport-security` and the `Secure` cookie. Without `--cacert`, curl refuses the certificate.

If it says 503, the shop isn't ready yet: wait until `boutique-production` is `Healthy`. If it already is, the computer has been asleep for a day: the certificate of its proxy in the mesh lasts 24 h, and isn't renewed meanwhile. A new pod gets a new one: `kubectl delete pod -n entrance -l gateway.networking.k8s.io/gateway-name=shop`.

## In AKS

It has a public address, <https://boutique-tfm.spaincentral.cloudapp.azure.com>, and a certificate of Let's Encrypt. The name is free: Azure gives it with the address. It only exists [during a session](../terraform/README.md#a-session) with production on.

The load balancer of Azure checks whether the door is alive by opening a connection (TCP). By default it would ask for the page and expect a 200; as over HTTP it answers with a redirect, it would take it for down and let nobody in.
