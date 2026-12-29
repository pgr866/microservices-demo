# Las llamadas de gRPC

*[English](README.md)*

Lo que los demás servicios pueden pedirle a este.

| Archivo | Qué es |
|---|---|
| [`CartService.cs`](CartService.cs) | Añade a un carrito, lo lee y lo vacía, después de comprobar la petición |
| [`HealthCheckService.cs`](HealthCheckService.cs) | Dice si está bien. No mira a Redis: si lo hiciera, un Redis caído reiniciaría todos los pods |
