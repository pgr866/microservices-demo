# Los contratos de los servicios

*[English](README.md)*

Cómo hablan los servicios entre sí: qué llamadas tiene cada uno, qué se le manda y qué contesta. Están escritos en Protocol Buffers, el lenguaje de gRPC, y de ellos se genera el código de cada servicio.

| Archivo | Qué es |
|---|---|
| [`demo.proto`](demo.proto) | Las llamadas de la tienda |
| [`grpc/health/v1/`](grpc/health/v1/README.es.md) | La comprobación de salud, que es la misma en cualquier servicio de gRPC |

Después de cambiar uno, cada servicio que lo usa vuelve a generar su código (apartado *Código generado* de su README).
