# The public entrance

The door of the shop from the internet, by HTTPS. It shows the scenario that plays production ([ADR 0026](../docs/adr/0026-the-public-entrance.md)). Nothing of the experiment goes through it: the campaign has no production, and k6 calls `frontend` inside the cluster.

| File | What it is |
|---|---|
| [`templates/gateway.yaml`](templates/gateway.yaml) | The door: a proxy of Istio that listens by HTTP and by HTTPS |
| [`templates/routes.yaml`](templates/routes.yaml) | Where each request goes |
| [`templates/certificates.yaml`](templates/certificates.yaml) | Who signs the certificate |
| [`values.yaml`](values.yaml) | The scenario of production, the name and the server of Let's Encrypt |

## How a request gets to the shop

1. It arrives at the door. If it comes by HTTP, it is sent to HTTPS.
2. The door ends the HTTPS, with the certificate that cert-manager gets and renews, and tells `frontend` that the request came by HTTPS. Only then does `frontend` mark its cookies as `Secure` ([`src/frontend`](../src/frontend/README.md#behind-tls)).
3. It goes to the `frontend` of the scenario of production. Each scenario says that it lets the door in ([`kustomize/components/entrance`](../kustomize/components/entrance)). As it is one more proxy of the mesh, B and D accept it with all their security.

Without a scenario of production, which is the default, it goes nowhere.

## In kind

It has no address from outside, and its certificate is a test one that no browser believes. To try it:

```sh
python3 argocd/scenario.py production boutique-d
kubectl get secret shop-tls -n entrance -o jsonpath='{.data.ca\.crt}' | base64 -d > /tmp/test-authority.crt
kubectl port-forward -n entrance svc/shop-istio 8443:443 &
curl -sD - -o /dev/null --cacert /tmp/test-authority.crt --resolve boutique.test:8443:127.0.0.1 https://boutique.test:8443/
```

It has to say `HTTP/2 200`, with `strict-transport-security` and the cookie `Secure`. Without `--cacert`, curl refuses the certificate.

If it says 503 with the shop up, the computer has slept for a day: the certificate of its proxy in the mesh lasts 24 h, and isn't renewed meanwhile. A new pod gets a new one: `kubectl delete pod -n entrance -l gateway.networking.k8s.io/gateway-name=shop`.

## In AKS

It has a public address, `https://boutique-tfm.spaincentral.cloudapp.azure.com`, and a certificate of Let's Encrypt, only while there is a scenario of production ([ADR 0030](../docs/adr/0030-the-staging-and-the-way-into-the-cluster.md)). `python3 azure/check.py aks entrance` tries it.
