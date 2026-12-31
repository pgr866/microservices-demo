# La entrada pública

*[English](README.md)*

La puerta de la tienda desde internet, por HTTPS. Enseña [producción](../argocd/README.es.md#producción), y solo está cuando está ella ([ADR 0026](../docs/adr/0026-the-public-entrance.md) y [0040](../docs/adr/0040-production-is-a-scenario-of-its-own.md)). Nada del experimento pasa por ella: la campaña no tiene producción, y k6 llama a `frontend` dentro del clúster.

| Archivo | Qué es |
|---|---|
| [`templates/gateway.yaml`](templates/gateway.yaml) | La puerta: un proxy de Istio que escucha por HTTP y por HTTPS |
| [`templates/routes.yaml`](templates/routes.yaml) | A dónde va cada petición |
| [`templates/certificates.yaml`](templates/certificates.yaml) | Quién firma el certificado |
| [`values.yaml`](values.yaml) | El nombre, y el servidor de Let's Encrypt |

## Cómo funciona

- **Gateway API:** el estándar de Kubernetes para la entrada desde fuera. Un **Gateway** es la puerta (puertos, nombre y certificado), y una **HTTPRoute** dice a qué Service va cada petición.
- **Es un Gateway de Istio:** su proxy tiene identidad del mesh, así que llega a `frontend` con toda la seguridad de producción puesta (`STRICT` y las reglas por identidad).
- **cert-manager:** el programa que pide y renueva los certificados. En kind usa una autoridad de prueba propia, y en AKS, [Let's Encrypt](https://letsencrypt.org), que es gratis y lo creen todos los navegadores.
- **Por HTTP solo hay una redirección a HTTPS.**

## Cómo llega una petición a la tienda

1. Llega a la puerta. Si viene por HTTP, se la manda a HTTPS.
2. La puerta termina el HTTPS, con el certificado que cert-manager consigue y renueva, y le dice a `frontend` que la petición llegó por HTTPS. Solo entonces marca `frontend` sus cookies como `Secure` ([`src/frontend`](../src/frontend/README.es.md#detrás-de-tls)).
3. Va al `frontend` de producción, que dice que deja entrar a la puerta ([`reference-grant.yaml`](../kustomize/overlays/production/reference-grant.yaml)).

**Por qué `Secure` y HSTS solo por HTTPS:** una cookie `Secure` solo la devuelve el navegador por HTTPS, y HSTS obliga a usarlo siempre. k6 llama a la tienda por HTTP dentro del clúster: con ellas puestas siempre, perdería su sesión en cada página.

## En kind

No tiene dirección desde fuera, y su certificado es uno de prueba que ningún navegador se cree. Para ver la tienda de producción en el navegador basta con [su `frontend`](../argocd/README.es.md#producción); para probar la puerta, con [producción en marcha](../argocd/README.es.md#producción):

```sh
kubectl get gateway,httproute,certificate -n entrance      # la puerta, sus rutas y si tiene certificado
kubectl get secret shop-tls -n entrance -o jsonpath='{.data.ca\.crt}' | base64 -d > /tmp/test-authority.crt
kubectl port-forward -n entrance svc/shop-istio 8443:443 &
curl -sD - -o /dev/null --cacert /tmp/test-authority.crt --resolve boutique.test:8443:127.0.0.1 https://boutique.test:8443/
```

Tiene que decir `HTTP/2 200`, con `strict-transport-security` y la cookie `Secure`. Sin `--cacert`, curl rechaza el certificado.

Si dice 503, la tienda aún no está lista: espera a que `boutique-production` salga `Healthy`. Si ya lo está, el ordenador ha estado dormido un día: el certificado de su proxy en el mesh dura 24 h, y mientras tanto no se renueva. Un pod nuevo recibe uno nuevo: `kubectl delete pod -n entrance -l gateway.networking.k8s.io/gateway-name=shop`.

## En AKS

Tiene una dirección pública, <https://boutique-tfm.spaincentral.cloudapp.azure.com>, y un certificado de Let's Encrypt. El nombre es gratis: lo da Azure con la dirección. Solo existe [durante una sesión](../terraform/README.es.md#una-sesión) con producción encendida.

El balanceador de Azure mira si la puerta vive abriendo una conexión (TCP). Por defecto pediría la página y esperaría un 200; como por HTTP contesta una redirección, la daría por caída y no dejaría entrar a nadie.
