# The logs

*[Español](README.es.md)*

So that they look like those of the other services.

| File | What it is |
|---|---|
| [`JsonLogFormatter.cs`](JsonLogFormatter.cs) | One line of JSON for each log, with the same names |
| [`LogLevelSetting.cs`](LogLevelSetting.cs) | Reads `LOG_LEVEL`, and refuses what the others refuse |
