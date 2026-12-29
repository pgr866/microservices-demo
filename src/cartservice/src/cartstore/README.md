# Where the carts are kept

*[Español](README.es.md)*

Two layers: what a cart is, and where it is kept. So Redis can be changed for the memory in the tests.

| File | What it is |
|---|---|
| [`ICartStore.cs`](ICartStore.cs) | What can be done with a cart: add, read and empty |
| [`CartStore.cs`](CartStore.cs) | How it is done. A cart lasts 48 h, as the cookie of `frontend` |
| [`ICartStorage.cs`](ICartStorage.cs) | What a storage has to know how to do |
| [`RedisCartStorage.cs`](RedisCartStorage.cs) | In Redis: adds in one atomic step, so that two additions at once both count, and fails at once if Redis is down |
| [`InMemoryCartStorage.cs`](InMemoryCartStorage.cs) | In memory: lost on restart, and not shared between replicas |
