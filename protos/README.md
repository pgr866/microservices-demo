# The contracts of the services

*[Español](README.es.md)*

How the services talk to each other: which calls each one has, what it is sent and what it answers. They are written in Protocol Buffers, the language of gRPC, and the code of each service is generated from them.

| File | What it is |
|---|---|
| [`demo.proto`](demo.proto) | The calls of the shop |
| [`grpc/health/v1/`](grpc/health/v1/README.md) | The health check, which is the same in any service of gRPC |

After changing one, each service that uses it regenerates its code (section *Generated code* of its README).
