# La comprobación de salud de gRPC

*[English](README.md)*

La llamada con la que cualquiera le pregunta a un servicio si está bien. Kubernetes la hace en cada probe.

| Archivo | Qué es |
|---|---|
| [`health.proto`](health.proto) | El contrato, como [lo publican los autores de gRPC](https://github.com/grpc/grpc-proto/blob/master/grpc/health/v1/health.proto) |
