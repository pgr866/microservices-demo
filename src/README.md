# The services

*[Español](README.es.md)*

The ten microservices of the shop. Each one has its README with every command, its tests and its images.

| Folder | Language, and what it does |
|---|---|
| [`frontend/`](frontend/README.md) | Go. The web page, which calls the others |
| [`cartservice/`](cartservice/README.md) | C#. The cart, in Redis |
| [`productcatalogservice/`](productcatalogservice/README.md) | Go. The products |
| [`currencyservice/`](currencyservice/README.md) | Node.js. The change of currency |
| [`paymentservice/`](paymentservice/README.md) | Node.js. The payment, a mock |
| [`shippingservice/`](shippingservice/README.md) | Go. The shipping, a mock |
| [`emailservice/`](emailservice/README.md) | Python. The email of the order, a mock |
| [`checkoutservice/`](checkoutservice/README.md) | Go. The purchase, which calls six services |
| [`recommendationservice/`](recommendationservice/README.md) | Python. Other products that may interest |
| [`adservice/`](adservice/README.md) | Java. The ads |
