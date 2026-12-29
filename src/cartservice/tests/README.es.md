# Los tests de cartservice

*[English](README.md)*

No necesitan red ni Redis. Cómo ejecutarlos: [el README del servicio](../README.es.md#tests-y-cobertura).

| Archivo | Qué es |
|---|---|
| [`CartServiceTests.cs`](CartServiceTests.cs) | Las llamadas de gRPC, y las peticiones que no son válidas |
| [`CartStoreTests.cs`](CartStoreTests.cs) | El carrito: sumar, la caducidad, y qué pasa cuando falla el almacén |
| [`RedisCartStorageTests.cs`](RedisCartStorageTests.cs) | La conexión con Redis: se comparte, y se reintenta si falla |
| [`HealthCheckServiceTests.cs`](HealthCheckServiceTests.cs) | La comprobación de salud, antes del apagado y durante él |
| [`StartupTests.cs`](StartupTests.cs) | Redis o la memoria, según `REDIS_ADDR` |
| [`JsonLogFormatterTests.cs`](JsonLogFormatterTests.cs) | Los logs en JSON |
| [`LogLevelSettingTests.cs`](LogLevelSettingTests.cs) | Los valores de `LOG_LEVEL` |
| [`cartservice.tests.csproj`](cartservice.tests.csproj) | Sus librerías |
| [`coverage.runsettings`](coverage.runsettings) | Lo que cuenta para la cobertura: el código generado, no |
