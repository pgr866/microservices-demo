# Los logs

*[English](README.md)*

Para que sean como los de los demás servicios.

| Archivo | Qué es |
|---|---|
| [`JsonLogFormatter.cs`](JsonLogFormatter.cs) | Una línea de JSON por cada log, con los mismos nombres |
| [`LogLevelSetting.cs`](LogLevelSetting.cs) | Lee `LOG_LEVEL`, y rechaza lo que rechazan los demás |
