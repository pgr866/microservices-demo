# La entrada pública

*[English](README.md)*

La puerta de la tienda desde internet, por HTTPS. Enseña [producción](../argocd/README.es.md#producción), y solo está cuando está ella ([ADR 0026](../docs/adr/0026-the-public-entrance.md) y [0040](../docs/adr/0040-production-is-a-scenario-of-its-own.md)). Nada del experimento pasa por ella: la campaña no tiene producción, y k6 llama a `frontend` dentro del clúster.

| Archivo | Qué es |
|---|---|
| [`templates/gateway.yaml`](templates/gateway.yaml) | La puerta: un proxy de Istio que escucha por HTTP y por HTTPS |
| [`templates/routes.yaml`](templates/routes.yaml) | A dónde va cada petición |
| [`templates/certificates.yaml`](templates/certificates.yaml) | Quién firma el certificado |
| [`values.yaml`](values.yaml) | El nombre, y el servidor de Let's Encrypt |

## Cómo llega una petición a la tienda

1. Llega a la puerta. Si viene por HTTP, se la manda a HTTPS.
2. La puerta termina el HTTPS, con el certificado que cert-manager consigue y renueva, y le dice a `frontend` que la petición llegó por HTTPS. Solo entonces marca `frontend` sus cookies como `Secure` ([`src/frontend`](../src/frontend/README.es.md#detrás-de-tls)).
3. Va al `frontend` de producción, que dice que deja entrar a la puerta ([`reference-grant.yaml`](../kustomize/overlays/production/reference-grant.yaml)). Como es un proxy más del mesh, producción lo acepta con toda su seguridad.

## En kind

No tiene dirección desde fuera, y su certificado es uno de prueba que ningún navegador se cree. Para probarla, con producción en marcha:

```sh
kubectl get secret shop-tls -n entrance -o jsonpath='{.data.ca\.crt}' | base64 -d > /tmp/test-authority.crt
kubectl port-forward -n entrance svc/shop-istio 8443:443 &
curl -sD - -o /dev/null --cacert /tmp/test-authority.crt --resolve boutique.test:8443:127.0.0.1 https://boutique.test:8443/
```

Tiene que decir `HTTP/2 200`, con `strict-transport-security` y la cookie `Secure`. Sin `--cacert`, curl rechaza el certificado.

Si dice 503 con la tienda en marcha, el ordenador ha estado dormido un día: el certificado de su proxy en el mesh dura 24 h, y mientras tanto no se renueva. Un pod nuevo recibe uno nuevo: `kubectl delete pod -n entrance -l gateway.networking.k8s.io/gateway-name=shop`.

## En AKS

Tiene una dirección pública, `https://boutique-tfm.spaincentral.cloudapp.azure.com`, y un certificado de Let's Encrypt.
