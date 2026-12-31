# La carga de la campaña (k6)

*[English](README.md)*

[k6](https://k6.io) hace de los usuarios de la tienda: una herramienta de pruebas de carga con scripts en JavaScript. Corre dentro del clúster, en su propio namespace.

| Archivo | Qué es |
|---|---|
| [`load.js`](load.js), [`lib/mix.js`](lib/mix.js) | **La carga:** `RATE` páginas por segundo (20), tarde lo que tarde la tienda en contestar, y cada cuánto se pide cada página |
| [`witness.js`](witness.js) | **El testigo:** dos veces por segundo, un usuario nuevo compra un producto, y se para en la primera página que falla |
| [`calibrate.js`](calibrate.js) | La carga en escalones: la calibración de la tasa, E1 y la demo del autoescalador |
| [`lib/run.js`](lib/run.js) | Lo que comparten los tres |
| [`run.sh`](run.sh), [`job.yaml`](job.yaml) | Una ejecución, y el Job que crea para cada k6 |
| [`collect.py`](collect.py) | Separa el log de cada k6 en su resumen y las páginas del testigo |
| [`mttr.py`](mttr.py) | Lo que costó un fallo: los dos tiempos de recuperación, o las compras que fallaron (H4) |
| [`slowdown.py`](slowdown.py) | Lo que costó el vecino ruidoso: cuántas veces más lentas fueron las páginas (H3) |
| [`namespace.yaml`](namespace.yaml), [`netpol.yaml`](netpol.yaml), [`kustomization.yaml`](kustomization.yaml) | Lo que Argo CD mantiene en el clúster: el namespace, con quién puede hablar k6, y los scripts |

## Cómo funciona

- **Usuario virtual (VU):** una copia del script, con su sesión (cookies, carrito).
- **Iteración:** para la carga, una página; para el testigo, una compra completa.
- **Modelo abierto (tasa constante), el de la campaña:** k6 empieza N páginas por segundo vaya como vaya la tienda, como los clientes reales.
- **Modelo cerrado (usuarios fijos), el que no se usa:** cada usuario pide la siguiente página cuando le llega la anterior. Si la tienda se atasca, todos esperan, dejan de pedir, y **los peores momentos no se miden**. Con el catálogo congelado 10 s, el p95 salía 49 ms con usuarios fijos y 1.002 ms a tasa constante (fallo 35).
- **Job:** el objeto de Kubernetes para tareas que terminan. Crea un pod, espera a que acabe y guarda cómo acabó.

### La carga y el testigo

- **La carga** es la misma en los 4 escenarios. De cada 100 páginas, 45 son de un producto, 20 la portada, 15 añadir al carrito, 10 el carrito, 5 cambiar de moneda y 5 pagar: muchos miran y pocos compran.
- **El testigo** mide lo que vive un cliente, aparte de la carga. Cada 0,5 s llega un usuario que entra, mira un producto, lo añade, compra y se va, o antes si una página le falla. Apunta cada página: cuándo la pidió, cuánto tardó y qué le contestaron. Va en su propio pod, para que la carga no lo frene.

## Ejecutarla

Con el escenario en marcha ([`argocd/`](../argocd/README.es.md#un-escenario)), desde la raíz del repositorio:

```sh
k6/run.sh boutique-a a-1                                     # la carga y el testigo
FAULT=chaos/e2-pod-kill.yaml k6/run.sh boutique-a a-2        # con un pod-kill en el minuto 2 de la medida
FAULT=chaos/e2b-gray.yaml k6/run.sh boutique-a a-3           # con un fallo gris de 90 s desde el minuto 2
FAULT=isolation/e3-neighbor.yaml k6/run.sh boutique-a a-4    # con un vecino ruidoso del minuto 2 al 4
FAULT=isolation/e3-intruder.yaml k6/run.sh boutique-a a-5    # un intruso, sin carga: ~80 s como mucho
RATE=50 WARMUP=30s DURATION=2m k6/run.sh boutique-c c-1      # con otra tasa y otra duración
k6/run.sh boutique-a cal-1 calibration                       # la calibración
```

`a-1` es el nombre de la ejecución: el que quieras. Una ejecución son **3 min de calentamiento,** que no cuentan, y **5 de medida**. Para una prueba rápida, de ~3 min, con el fallo al minuto de medir:

```sh
FAULT=chaos/e2-pod-kill.yaml FAULT_AT=1m WARMUP=30s DURATION=2m k6/run.sh boutique-a prueba
```

`run.sh`:

1. **Comprueba** que no hay otra ejecución en marcha, que los scripts del clúster son los de esta copia del repositorio y que el escenario es lo que dice git.
2. **Crea la carga y el testigo,** dos Jobs (`load-a-1` y `witness-a-1`).
3. **Provoca el fallo** en su momento ([`chaos/`](../chaos/README.es.md) o [`isolation/`](../isolation/README.es.md)).
4. **Guarda los logs, dice lo que costó el fallo** y vuelve a comprobar que el escenario es lo que dice git.

Termina con el código 1 y el motivo (`NOT VALID`) si el fallo no fue el que se pidió o si algo cambió el escenario. Si k6 perdió iteraciones, también lo dice: la tienda recibió menos carga de la pedida. La campaña entera es también una sola orden: [`campaign/`](../campaign/README.es.md).

## Ver lo que mide

**Mientras corre,** en los paneles [Witness user y Scenario](../observability/README.es.md#grafana) de Grafana: k6 manda sus números a Prometheus cada 5 s. Y en el clúster:

```sh
kubectl get pods -n k6                                          # la carga y el testigo
kubectl logs -n k6 job/witness-a-1 -c k6 --tail=5 --follow      # cada página del testigo, según la pide
```

**Al acabar,** lo dice en el terminal. Así acabó un pod-kill en D:

```text
witness: 0 of 124 purchases failed (0.0 %)
  pod ready: 5 s after (productcatalogservice-74f769595f-pbfcf)
  user served again: 0.0 s after
```

Y queda en `results/<ejecución>/`, que no está en git:

| Archivo | Qué guarda |
|---|---|
| `run.json` | El escenario, las tasas, cuánto duró y cuándo |
| `<papel>.log`, `<papel>.state` | El log de cada k6, y cómo terminó |
| `<papel>-summary.json` | Los números exactos de la ejecución, con el calentamiento aparte |
| `witness-requests.csv` | Cada página del testigo: cuándo, cuánto tardó, qué se contestó |
| `scenario.json` | El commit que se midió |
| `fault.json`, `mttr.json` o `slowdown.json` | Qué hizo el fallo, y lo que costó |

## Los dos MTTR

El **MTTR** (*Mean Time to Repair*) es lo que se tarda en recuperarse de un fallo. Hay dos, desde el momento en que Chaos Mesh actuó:

- **El de Kubernetes:** hasta que el pod nuevo está listo.
- **El del usuario:** hasta que el testigo va como antes. Primero se mira cómo iba en el minuto anterior: su peor trozo de 10 s (casi siempre, el 100 % de páginas buenas) es la línea base. Se da por atendido en el primer momento a partir del cual, durante 30 s, cada trozo de 10 s llega a esa línea. Así, un error suelto no alarga la espera, y unos segundos buenos en mitad del fallo no la acortan ([ADR 0005](../docs/adr/0005-metric-time-to-served-again.md)).

No son lo mismo: con la resiliencia, el pod puede tardar algo más en estar listo y el usuario no nota nada.

## La calibración

Sube la tasa de 20 en 20 páginas por segundo, hasta 300, 2 min en cada escalón, contra A, y se para en el primero que no aguanta. **Un escalón aguanta** si fallan menos del 1 % de las peticiones, si su p95 no pasa del doble que el del primero (todavía no hay cola) y si k6 envió todo lo pedido. La **saturación** es el último que aguanta.

**La tasa de la campaña es el 60 % de la saturación** ([ADR 0006](../docs/adr/0006-calibration-of-the-rate.md)). Queda margen para que las diferencias sean de los escenarios y no de la cola: al 60 % de uso, una petición espera de media 1,5 veces lo que tarda en atenderse; al 90 %, 9 veces.

En AKS, A se saturó a 80 páginas/s, así que **la campaña va a 48** ([ADR 0043](../docs/adr/0043-the-rate-and-the-limits-of-the-campaign.md)). En kind el número no significa nada, porque los cinco nodos comparten un ordenador.

## Decisiones

- **Dentro del mesh,** con su propio proxy: si no, el mTLS `STRICT` de B y D rechazaría sus peticiones. Llama al Service de `frontend`, nunca a la entrada pública.
- **En el pool `carga` y con los mismos recursos en los 4,** fuera de la tienda.
- **k6 espera 10 s por página, y `frontend` corta a los 5,** para que el fallo lo dé la tienda y no k6.
- **Sin reintentos:** un reintento podría salir bien y esconder el fallo provocado.
- **Los usuarios virtuales se crean antes de empezar.** A 48 páginas por segundo, si la tienda se atasca 10 s, hacen falta unos 500 a la vez; sin uno libre, la iteración se pierde. **Una ejecución con iteraciones perdidas no vale** (fallo 36).
- **La latencia, como histograma.** k6 da un p95 por página y por código de respuesta, y promediarlos no da el p95 real: se suman los histogramas, y el p95 se calcula después (fallo 37).

Las medidas que hay detrás están en la [nota](../docs/notes/load.md); los fallos, en el [catálogo](../docs/fault-catalog.md) (del 35 al 38).
