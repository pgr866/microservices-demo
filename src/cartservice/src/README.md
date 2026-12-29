# The code of cartservice

*[Español](README.es.md)*

The service, in C# with ASP.NET Core.

| File | What it is |
|---|---|
| [`Program.cs`](Program.cs) | The start: the logs and the orderly shutdown |
| [`Startup.cs`](Startup.cs) | What it is made of: Redis if there is `REDIS_ADDR`, the memory if there isn't |
| [`appsettings.json`](appsettings.json) | The settings of ASP.NET Core: HTTP/2, which gRPC needs, and how much its libraries log |
| [`cartservice.csproj`](cartservice.csproj) | Its libraries, and how it is compiled |
| [`services/`](services/README.md) | The calls of gRPC |
| [`cartstore/`](cartstore/README.md) | Where the carts are kept |
| [`logging/`](logging/README.md) | The logs in JSON |
| [`protos/`](protos/README.md) | The contract |
