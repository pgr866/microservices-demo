# The tests of cartservice

*[Español](README.es.md)*

They need neither a network nor Redis. How to run them: [the README of the service](../README.md#testing-and-coverage).

| File | What it is |
|---|---|
| [`CartServiceTests.cs`](CartServiceTests.cs) | The calls of gRPC, and the requests that aren't valid |
| [`CartStoreTests.cs`](CartStoreTests.cs) | The cart: adding, the expiry, and what happens when the storage fails |
| [`RedisCartStorageTests.cs`](RedisCartStorageTests.cs) | The connection to Redis: it is shared, and tried again if it fails |
| [`HealthCheckServiceTests.cs`](HealthCheckServiceTests.cs) | The health check, before and during the shutdown |
| [`StartupTests.cs`](StartupTests.cs) | Redis or the memory, by `REDIS_ADDR` |
| [`JsonLogFormatterTests.cs`](JsonLogFormatterTests.cs) | The logs in JSON |
| [`LogLevelSettingTests.cs`](LogLevelSettingTests.cs) | The values of `LOG_LEVEL` |
| [`cartservice.tests.csproj`](cartservice.tests.csproj) | Its libraries |
| [`coverage.runsettings`](coverage.runsettings) | What counts for the coverage: the generated code doesn't |
