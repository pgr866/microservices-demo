# La carga de la campaña (k6)

*[English](README.md)*

[k6](https://k6.io) hace de los usuarios de la tienda, desde dentro del clúster, en su propio namespace. Las medidas y por qué es así están en la [nota](../docs/notas/load.md); los fallos, en el [catálogo](../docs/fault-catalog.md) (del 35 al 38).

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

## Ejecutarla

Con el escenario en marcha ([`argocd/README.es.md`](../argocd/README.es.md#un-escenario)), desde la raíz del repositorio:

```sh
k6/run.sh boutique-a a-1                                     # la carga y el testigo
FAULT=chaos/e2-pod-kill.yaml k6/run.sh boutique-a a-2        # con un pod-kill en el minuto 2 de la medida
FAULT=isolation/e3-neighbor.yaml k6/run.sh boutique-a a-3    # con un vecino ruidoso del minuto 2 al 4
FAULT=isolation/e3-intruder.yaml k6/run.sh boutique-a a-4    # un intruso, sin carga: ~80 s como mucho
RATE=50 WARMUP=30s DURATION=2m k6/run.sh boutique-c c-1      # otra tasa y otra duración
k6/run.sh boutique-a cal-1 calibration                       # la calibración
```

Una ejecución son 3 min de calentamiento, que no cuentan, y 5 de medida. `run.sh`:

1. **Comprueba** que no hay otra ejecución en marcha, que los scripts del clúster son los de esta copia del repositorio, que el escenario es lo que dice git y que el fallo puede hacer su trabajo.
2. **Crea la carga y el testigo,** cada uno en su propio pod, para que la carga no pueda retrasar al testigo.
3. **Provoca el fallo** en su momento ([`chaos/`](../chaos/README.es.md) o [`isolation/`](../isolation/README.es.md)).
4. **Guarda los logs, dice lo que costó el fallo** y vuelve a comprobar que el escenario es lo que dice git.

Termina con el código 1 y el motivo (`NOT VALID`) si el fallo no fue el que se pidió o si algo cambió el escenario. Si k6 perdió iteraciones, también lo dice: la tienda recibió menos carga de la pedida. La campaña entera es también una sola orden: [`campaign/`](../campaign/README.es.md).

Lo que deja en `results/<ejecución>/`, que no está en git:

| Archivo | Qué guarda |
|---|---|
| `run.json` | El escenario, las tasas, cuánto duró y cuándo |
| `<papel>.log`, `<papel>.state` | El log de cada k6, y cómo terminó |
| `<papel>-summary.json` | Los números exactos de la ejecución, con el calentamiento aparte |
| `witness-requests.csv` | Cada página del testigo: cuándo, cuánto tardó, qué se contestó |
| `scenario.json` | El commit que se midió |
| `fault.json`, `mttr.json` o `slowdown.json` | Qué hizo el fallo, y lo que costó |

Mientras corre, k6 manda sus métricas a Prometheus cada 5 s, para los paneles y el CSV de [`observability/`](../observability/README.es.md).

## La calibración

Sube la tasa de 20 a 300 páginas por segundo, 2 min en cada escalón, contra el escenario A, y termina en el primer escalón que falla: un 1 % de fallos, un p95 de más del doble que el del primer escalón, o iteraciones que k6 no envió. La tasa de la campaña es el 60 % del último escalón que aguantó ([ADR 0006](../docs/adr/0006-calibration-of-the-rate.md)). En kind el número no significa nada, porque los cinco nodos comparten una máquina: se mide en AKS.
