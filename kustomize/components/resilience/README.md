# The resilience factor

*[Español](README.es.md)*

Everything that sets C apart from A, and D apart from B.

| File | What it is |
|---|---|
| [`kustomization.yaml`](kustomization.yaml) | Joins the other four |
| [`stateless.yaml`](stateless.yaml) | Two replicas of the ten services that keep no state, spread over the nodes, and a pause of 5 s before stopping. Redis stays at one: with two, each would have its own carts |
| [`startup.yaml`](startup.yaml) | A startup probe: it asks every second whether the service has started, so that a new pod gets traffic sooner |
| [`pdb-shop.yaml`](pdb-shop.yaml) | A PodDisruptionBudget for each service: emptying a node can't take its two replicas at once |
| [`circuit-breaker.yaml`](circuit-breaker.yaml) | The circuit breaker of the catalog: a replica that fails 5 times in a row stops getting calls for a while |
