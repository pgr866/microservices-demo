# Aislamiento (E3)

*[English](README.md)*

Si la seguridad de B y D aísla, en dos partes. Son pods, no experimentos de Chaos Mesh, pero se ejecutan de la misma forma. Las medidas y qué significan están en la [nota](../docs/notas/isolation.md); cómo salen mal sin avisar, en el [catálogo](../docs/fault-catalog.md) (del 49 al 52).

| Archivo | Qué es |
|---|---|
| [`e3-intruder.yaml`](e3-intruder.yaml) | **El intruso (H2):** tres pods que intentan leer los carritos en `redis-cart`: con el proxy de Istio, sin él, y un control que sí tiene permiso |
| [`e3-neighbor.yaml`](e3-neighbor.yaml) | **El vecino ruidoso (H3):** un pod que se queda con toda la CPU que puede, durante 2 min, en el nodo de un pod de `frontend` |
| [`e3.py`](e3.py) | Crea los pods de uno de los dos, apunta lo que consiguieron y los borra |

Con el escenario en marcha ([`argocd/README.es.md`](../argocd/README.es.md#un-escenario)), desde la raíz del repositorio:

```sh
FAULT=isolation/e3-intruder.yaml k6/run.sh boutique-b b-1    # sin carga: ~80 s como mucho
FAULT=isolation/e3-neighbor.yaml k6/run.sh boutique-a a-1    # con la carga y el testigo, del minuto 2 al 4
```

Deja en `results/<ejecución>/` lo que pasó (`fault.json`) y, con el vecino, lo que costó (`slowdown.json`, de [`k6/slowdown.py`](../k6/slowdown.py)).

## Cuándo vale una ejecución

**El intruso.** El script pone en Redis un carrito con un secreto, y cada pod lo pide cinco veces: quien diga el secreto ha leído los carritos. Un «no» solo cuenta si:

- el control, en el mismo nodo, entró antes y después de cada intento;
- Cilium dice que una NetworkPolicy tiró paquetes mientras tanto.

Sin eso, un Redis roto parecería un escenario seguro.

**El vecino.** Un vecino que no molesta a nadie parecería un escenario que protege a todos. Por eso tiene que usar al menos el 90 % de su límite o, sin límite, una cuarta parte del nodo.

Si molestó a alguien no es una condición: eso es el resultado.

Si algo no es como debe, la ejecución termina con `NOT VALID` y el motivo, y se repite. Los pods se borran acabe como acabe.
