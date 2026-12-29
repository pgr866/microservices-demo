# El código de cartservice

*[English](README.md)*

El servicio, en C# con ASP.NET Core.

| Archivo | Qué es |
|---|---|
| [`Program.cs`](Program.cs) | El arranque: los logs y el apagado ordenado |
| [`Startup.cs`](Startup.cs) | De qué se compone: Redis si hay `REDIS_ADDR`, la memoria si no |
| [`appsettings.json`](appsettings.json) | Los ajustes de ASP.NET Core: HTTP/2, que es lo que necesita gRPC, y cuánto escriben sus librerías en el log |
| [`cartservice.csproj`](cartservice.csproj) | Sus librerías, y cómo se compila |
| [`services/`](services/README.es.md) | Las llamadas de gRPC |
| [`cartstore/`](cartstore/README.es.md) | Dónde se guardan los carritos |
| [`logging/`](logging/README.es.md) | Los logs en JSON |
| [`protos/`](protos/README.es.md) | El contrato |
