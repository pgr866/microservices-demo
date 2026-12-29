# The health check of gRPC

*[Español](README.es.md)*

The call with which anybody asks a service whether it is well. Kubernetes does it in each probe.

| File | What it is |
|---|---|
| [`health.proto`](health.proto) | The contract, as [the authors of gRPC publish it](https://github.com/grpc/grpc-proto/blob/master/grpc/health/v1/health.proto) |
