# Los servicios

*[English](README.md)*

Los diez microservicios de la tienda. Cada uno tiene su README con todas sus órdenes, sus tests y sus imágenes.

| Carpeta | Lenguaje, y qué hace |
|---|---|
| [`frontend/`](frontend/README.es.md) | Go. La web, que llama a los demás |
| [`cartservice/`](cartservice/README.es.md) | C#. El carrito, en Redis |
| [`productcatalogservice/`](productcatalogservice/README.es.md) | Go. Los productos |
| [`currencyservice/`](currencyservice/README.es.md) | Node.js. El cambio de moneda |
| [`paymentservice/`](paymentservice/README.es.md) | Node.js. El pago, de mentira |
| [`shippingservice/`](shippingservice/README.es.md) | Go. El envío, de mentira |
| [`emailservice/`](emailservice/README.es.md) | Python. El correo del pedido, de mentira |
| [`checkoutservice/`](checkoutservice/README.es.md) | Go. La compra, que llama a seis servicios |
| [`recommendationservice/`](recommendationservice/README.es.md) | Python. Otros productos que pueden interesar |
| [`adservice/`](adservice/README.es.md) | Java. Los anuncios |
