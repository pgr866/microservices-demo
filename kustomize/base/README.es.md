# La base

*[English](README.md)*

Lo que tienen en común todos los escenarios: los diez servicios y `redis-cart`, sin ningún factor del experimento. El archivo de cada servicio tiene su Deployment, su Service y su ServiceAccount.

| Archivo | Qué es |
|---|---|
| [`kustomization.yaml`](kustomization.yaml) | La lista de archivos, las imágenes, y el parche para todos los pods |
| [`every-pod.yaml`](every-pod.yaml) | Lo que comparten los once pods: el pool de nodos `app`, un usuario que no es root y los mínimos privilegios |
| [`adservice.yaml`](adservice.yaml) | [`adservice`](../../src/adservice/README.es.md) |
| [`cartservice.yaml`](cartservice.yaml) | [`cartservice`](../../src/cartservice/README.es.md), y `redis-cart`, que guarda los carritos |
| [`checkoutservice.yaml`](checkoutservice.yaml) | [`checkoutservice`](../../src/checkoutservice/README.es.md) |
| [`currencyservice.yaml`](currencyservice.yaml) | [`currencyservice`](../../src/currencyservice/README.es.md) |
| [`emailservice.yaml`](emailservice.yaml) | [`emailservice`](../../src/emailservice/README.es.md) |
| [`frontend.yaml`](frontend.yaml) | [`frontend`](../../src/frontend/README.es.md), con el plazo de cada página, 5 s |
| [`paymentservice.yaml`](paymentservice.yaml) | [`paymentservice`](../../src/paymentservice/README.es.md) |
| [`productcatalogservice.yaml`](productcatalogservice.yaml) | [`productcatalogservice`](../../src/productcatalogservice/README.es.md) |
| [`recommendationservice.yaml`](recommendationservice.yaml) | [`recommendationservice`](../../src/recommendationservice/README.es.md) |
| [`shippingservice.yaml`](shippingservice.yaml) | [`shippingservice`](../../src/shippingservice/README.es.md) |

Ningún contenedor dice cuánta CPU ni cuánta memoria necesita: eso es del [factor de seguridad](../components/security/README.es.md).
