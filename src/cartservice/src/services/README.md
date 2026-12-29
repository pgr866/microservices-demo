# The calls of gRPC

*[Español](README.es.md)*

What the other services can ask of this one.

| File | What it is |
|---|---|
| [`CartService.cs`](CartService.cs) | Adds to a cart, reads it and empties it, after checking the request |
| [`HealthCheckService.cs`](HealthCheckService.cs) | Says whether it is well. It doesn't look at Redis: if it did, Redis being down would restart every pod |
