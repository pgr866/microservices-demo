# Aislamiento (E3)

*[English](README.md)*

Si la seguridad de B y D aísla, en dos partes: un **intruso** que intenta leer los carritos (H2) y un **vecino ruidoso** que se queda con la CPU de su nodo (H3). Son pods, no experimentos de Chaos Mesh, pero se ejecutan de la misma forma.

| Archivo | Qué es |
|---|---|
| [`e3-intruder.yaml`](e3-intruder.yaml) | **El intruso:** tres pods que intentan leer los carritos en `redis-cart`: con el proxy de Istio, sin él, y un control que sí tiene permiso |
| [`e3-neighbor.yaml`](e3-neighbor.yaml) | **El vecino ruidoso:** un pod que se queda con toda la CPU que puede, durante 2 min, en el nodo de un pod de `frontend` |
| [`e3.py`](e3.py) | Crea los pods de uno de los dos, apunta lo que consiguieron y los borra |

## El intruso

**Movimiento lateral:** entrar en un pod comprometido y saltar desde él a otros servicios. Redis no tiene contraseña: en A y C, cualquier pod lee los carritos.

| Pod | Cómo es | Qué prueba |
|---|---|---|
| `intruder` | Con proxy y la ServiceAccount `default`, como cualquier pod nuevo | La NetworkPolicy y la AuthorizationPolicy. `STRICT` lo deja pasar, porque su proxy ya cifra |
| `intruder-plain` | Sin proxy: habla sin cifrar y no tiene identidad | Además, mTLS `STRICT` |
| `impostor` | **El control:** se hace pasar por `cartservice`, con su etiqueta y su ServiceAccount, y tiene que entrar siempre | Que Redis contesta |

- **Los tres cumplen Pod Security y Kyverno,** para que solo pueda pararlos la red. Un intruso rechazado al crearse no probaría nada del movimiento lateral.
- **El control hace falta** porque, con Redis caído, el intruso recibe el mismo error que cuando lo para la seguridad (fallo 49).

## El vecino ruidoso

- **Cómo reparte el kernel la CPU:** cada pod usa la que quiera mientras sobre. Cuando falta, se reparte según lo que reservó cada uno. El límite se aplica siempre.
- **Es un pod con `stress-ng`,** con un hilo por CPU, en el nodo de un `frontend`, por el que pasan todas las páginas.
- **Reserva 200m y no dice límite.** En A y C no tiene ninguno; en B y D se lo pone el `LimitRange`, 200m. **Es lo único que cambia** ([ADR 0009](../docs/adr/0009-the-noisy-neighbor.md)). No reserva más porque superaría ese límite, y B y D lo rechazarían.
- **El número de H3:** cuántas veces más lentas son las páginas más lentas del testigo (p95) con el vecino que en los 2 min anteriores de la misma ejecución. 1 es que no lo notó.

## Ejecutarlos

Con el escenario en marcha ([`argocd/`](../argocd/README.es.md#un-escenario)), desde la raíz del repositorio:

```sh
FAULT=isolation/e3-intruder.yaml k6/run.sh boutique-d d-1    # sin carga: ~80 s como mucho
FAULT=isolation/e3-neighbor.yaml k6/run.sh boutique-a a-1    # con la carga y el testigo, del minuto 2 al 4
```

El intruso, en D, acaba así; en A y C dice `in 5 of 5 attempts`:

```text
intruder: read the carts in 0 of 5 attempts; stopped by the NetworkPolicy
intruder-plain: read the carts in 0 of 5 attempts; stopped by the NetworkPolicy
```

Deja en `results/<ejecución>/` lo que pasó (`fault.json`) y, con el vecino, lo que costó (`slowdown.json`, de [`k6/slowdown.py`](../k6/slowdown.py)).

**Verlo mientras pasa:**

```sh
kubectl get pods -n boutique-a -l app.kubernetes.io/part-of=e3 -o wide --watch       # los pods de la prueba, y en qué nodo
kubectl top pods -n boutique-a --containers | grep -E 'neighbor|frontend'            # la CPU que se lleva el vecino
```

Y en Grafana, el panel [Isolation (E3)](../observability/README.es.md#grafana).

## Cuándo vale una ejecución

**El intruso.** El script pone en Redis un carrito con un secreto, y cada pod lo pide cinco veces: quien diga el secreto ha leído los carritos. Un «no» solo cuenta si:

- el control, en el mismo nodo, entró antes y después de cada intento;
- Cilium dice que una NetworkPolicy tiró paquetes mientras tanto.

Sin eso, un Redis roto parecería un escenario seguro.

**El vecino.** Un vecino que no molesta a nadie parecería un escenario que protege a todos. Por eso tiene que usar al menos el 90 % de su límite o, sin límite, una cuarta parte del nodo. Si molestó a alguien no es una condición: eso es el resultado.

Si algo no es como debe, la ejecución termina con `NOT VALID` y el motivo, y se repite. Los pods se borran acabe como acabe.

## Lo que dio en kind

| Escenario | Intruso: lecturas | Vecino: veces más lento | `frontend`, esperando por una CPU |
|---|---|---|---|
| **A** | 40 de 40 | 5,6-8,5 | 27-31 % del tiempo |
| **B** | 0 de 40 | 1,00-1,05 | Menos del 1 % |
| **C** | 40 de 40 | 3,9-5,6 | 14-16 % del tiempo |
| **D** | 0 de 40 | 1,00-1,04 | Menos del 1 % |

- **A los intrusos de B y D los paró siempre la NetworkPolicy.** El impostor entró en los cuatro: la frontera real es quién puede crear pods ([RBAC](../kustomize/components/security/README.es.md#hasta-dónde-llega)).
- **En AKS, el vecino es peor.** En la sesión 2, en A tiró la tienda: falló entre el 62 y el 75 % de las páginas del testigo, y no hay p95 que comparar. Cuenta como peor que cualquier otro número (fallo 75).

Las medidas, en la [nota](../docs/notes/isolation.md); cómo sale mal sin avisar, en el [catálogo](../docs/fault-catalog.md) (del 49 al 52).
