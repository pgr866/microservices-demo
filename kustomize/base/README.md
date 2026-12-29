# The base

*[Español](README.es.md)*

What every scenario has in common: the ten services and `redis-cart`, without any factor of the experiment. The file of each service has its Deployment, its Service and its ServiceAccount.

| File | What it is |
|---|---|
| [`kustomization.yaml`](kustomization.yaml) | The list of files, the images, and the patch for every pod |
| [`every-pod.yaml`](every-pod.yaml) | What the eleven pods share: the node pool `app`, a user that isn't root and the least privileges |
| [`adservice.yaml`](adservice.yaml) | [`adservice`](../../src/adservice/README.md) |
| [`cartservice.yaml`](cartservice.yaml) | [`cartservice`](../../src/cartservice/README.md), and `redis-cart`, which keeps the carts |
| [`checkoutservice.yaml`](checkoutservice.yaml) | [`checkoutservice`](../../src/checkoutservice/README.md) |
| [`currencyservice.yaml`](currencyservice.yaml) | [`currencyservice`](../../src/currencyservice/README.md) |
| [`emailservice.yaml`](emailservice.yaml) | [`emailservice`](../../src/emailservice/README.md) |
| [`frontend.yaml`](frontend.yaml) | [`frontend`](../../src/frontend/README.md), with the deadline of each page, 5 s |
| [`paymentservice.yaml`](paymentservice.yaml) | [`paymentservice`](../../src/paymentservice/README.md) |
| [`productcatalogservice.yaml`](productcatalogservice.yaml) | [`productcatalogservice`](../../src/productcatalogservice/README.md) |
| [`recommendationservice.yaml`](recommendationservice.yaml) | [`recommendationservice`](../../src/recommendationservice/README.md) |
| [`shippingservice.yaml`](shippingservice.yaml) | [`shippingservice`](../../src/shippingservice/README.md) |

No container says how much CPU nor memory it needs: that belongs to the [security factor](../components/security/README.md).
