# El factor de resiliencia

*[English](README.md)*

Todo lo que distingue a C de A, y a D de B.

| Archivo | Qué es |
|---|---|
| [`kustomization.yaml`](kustomization.yaml) | Junta los otros cuatro |
| [`stateless.yaml`](stateless.yaml) | Dos réplicas de los diez servicios que no guardan estado, repartidas por los nodos, y una pausa de 5 s antes de parar. Redis se queda en una: con dos, cada una tendría sus propios carritos |
| [`startup.yaml`](startup.yaml) | Una startup probe: pregunta cada segundo si el servicio ya ha arrancado, para que un pod nuevo reciba tráfico antes |
| [`pdb-shop.yaml`](pdb-shop.yaml) | Un PodDisruptionBudget para cada servicio: vaciar un nodo no puede llevarse sus dos réplicas a la vez |
| [`circuit-breaker.yaml`](circuit-breaker.yaml) | El circuit breaker del catálogo: una réplica que falla 5 veces seguidas deja de recibir llamadas durante un rato |
