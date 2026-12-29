# Las piezas de la entrada

*[English](README.md)*

Los objetos de la entrada pública. Cómo pasa por ellos una petición: [`entrance/`](../README.es.md#cómo-llega-una-petición-a-la-tienda).

| Archivo | Qué es |
|---|---|
| [`gateway.yaml`](gateway.yaml) | La puerta: un proxy de Istio que escucha por HTTP y por HTTPS |
| [`routes.yaml`](routes.yaml) | Lo que llega por HTTPS va al `frontend` de producción; lo que llega por HTTP se manda a HTTPS |
| [`certificates.yaml`](certificates.yaml) | Quién firma el certificado: Let's Encrypt en AKS, y una autoridad de prueba en kind |
