# Dónde se guardan los carritos

*[English](README.md)*

Dos capas: qué es un carrito, y dónde se guarda. Así, en los tests, Redis se puede cambiar por la memoria.

| Archivo | Qué es |
|---|---|
| [`ICartStore.cs`](ICartStore.cs) | Lo que se puede hacer con un carrito: añadir, leer y vaciar |
| [`CartStore.cs`](CartStore.cs) | Cómo se hace. Un carrito dura 48 h, como la cookie de `frontend` |
| [`ICartStorage.cs`](ICartStorage.cs) | Lo que tiene que saber hacer un almacén |
| [`RedisCartStorage.cs`](RedisCartStorage.cs) | En Redis: suma en un paso atómico, para que cuenten dos sumas hechas a la vez, y falla al momento si Redis está caído |
| [`InMemoryCartStorage.cs`](InMemoryCartStorage.cs) | En memoria: se pierde al reiniciar, y no se comparte entre réplicas |
