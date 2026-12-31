# La campaña

*[English](README.md)*

Todos los experimentos, en todos los escenarios, varias veces, con una sola orden. Una ejecución es [`k6/run.sh`](../k6/README.es.md); aquí está lo que la rodea: qué ejecuciones hay y en qué orden, y si cada una vale.

| Archivo | Qué es |
|---|---|
| [`campaign.toml`](campaign.toml) | El plan de la campaña: qué experimentos, en qué escenarios, cuántas rondas, a qué tasa |
| [`pilot.toml`](pilot.toml) | El del piloto, en kind |
| [`campaign.py`](campaign.py) | Recorre un plan. Para cada ejecución: despliega el escenario, hace el experimento, borra el escenario y repite la ejecución si no vale |
| [`results.py`](results.py) | Dice si cada ejecución vale y cuáles son sus números |
| [`lab/short.toml`](lab/short.toml), [`lab/aks.toml`](lab/aks.toml) | Dos planes cortos, para después de un cambio que podría mover una medida: en kind (~23 min) y en AKS (~55 min) |

## Cómo funciona

- **Piloto:** la campaña en pequeño, en kind, para encontrar errores del método. **Campaña:** la medida de verdad, en AKS.
- **Plan:** la lista de todo lo que se va a medir. Se escribe antes de empezar, para no cambiarlo según salgan los resultados, y es el único sitio que lo dice.
- **Ejecución:** medir una vez un experimento en un escenario, ~10 min. 3 de calentamiento, que no cuentan ([ADR 0013](../docs/adr/0013-the-warm-up.md)), y 5 de medida, con el fallo en el minuto 2.
- **Ronda:** cada experimento una vez en cada uno de sus escenarios. ~3 h 35 min en AKS.
- **Sesión:** un día de clúster encendido. `sessions = [3, 2]` son tres rondas en la primera y dos en la segunda.

En cada ejecución, `campaign.py` despliega el escenario desde cero (con Redis vacío), mide, lo borra, saca los números de Prometheus a CSV y decide si vale. **Solo existe el escenario que se mide.**

| Experimento | Qué hace | Hipótesis | Escenarios |
|---|---|---|---|
| `e1` | Tres escalones de 2 min, a la mitad, una vez y una vez y media la tasa, sin fallos. Se compara el de en medio ([ADR 0012](../docs/adr/0012-what-e1-compares.md)) | H1 | A0, A, B, C, D |
| `e2` | Mata un pod del catálogo | H4a, H4b | A, B, C, D |
| `e2b` | Un fallo gris de 90 s | H4c | A, B, C, D, C′ |
| `e3i` | El intruso | H2 | A, B, C, D |
| `e3n` | El vecino ruidoso | H3 | A, B, C, D |
| `ref` | A sin ningún fallo, al abrir la sesión y al cerrar cada ronda: si el clúster sigue igual | | A |

## Ejecutarla

Con Argo CD en el commit de esta copia del repositorio ([cómo](../argocd/README.es.md#otra-revisión)):

```sh
python3 campaign/campaign.py plan campaign/pilot.toml       # el orden y cuánto tarda; no ejecuta nada
python3 campaign/campaign.py run campaign/pilot.toml        # toda, o lo que falte
python3 campaign/campaign.py index campaign/pilot.toml      # una fila para cada ejecución, y lo que falta
analysis/run.sh results/pilot/measures.csv                  # lo que dice de cada hipótesis
```

- **Para probarla,** el plan corto, de 6 ejecuciones y ~23 min: `campaign/lab/short.toml`.
- **Una parte:** `--session 1`, `--round 2` o `--run r1-e2-a`.
- **Se puede parar en cualquier momento.** La misma orden sigue con lo que falta: lo hecho es lo que hay en `results/<plan>/`.
- **Mientras corre,** no hagas push a la rama que lee Argo CD ni cambies esta copia del repositorio.
- **En kind,** deja el ordenador enchufado y solo, y [míralo antes](../kind/README.es.md#antes-de-medir): nada se da cuenta de que estaba ocupado.

### Lo que deja

En `results/<plan>/`, una carpeta para cada intento, también los que no valen, y:

- **`index.csv`:** una fila para cada intento: `valid` (vale), `not valid` (no vale), con el motivo, `cut` (cortada) o `missing` (falta).
- **`measures.csv`:** todos los números de las ejecuciones que valen, que es lo que lee [el análisis](../analysis/README.es.md). `inf` es un número peor que cualquiera que se pudiera medir; vacío, uno que falta.

## Reglas fijadas antes de medir

- **5 rondas, 3 un día y 2 otro.** Si dos escenarios fueran iguales, la probabilidad de que los 5 valores de uno quedaran todos a un lado de los 5 del otro sería del 0,8 %. Con 3 rondas sería del 10 %, y ningún contraste podría salir.
- **El orden:** dentro de cada experimento, los escenarios van seguidos, para que lo que se compara quede cerca en el tiempo. Lo sortea la semilla del plan, y cada segunda ronda va al revés, para que el paso de las horas afecte igual a todos ([ADR 0011](../docs/adr/0011-order-and-repetition-of-the-runs.md)).
- **Una ejecución solo se repite si no vale, nunca por su número,** y tres intentos como mucho. No vale si no acabó, si el fallo no fue el pedido, si k6 perdió iteraciones, si el escenario no era el de git o si faltan datos ([ADR 0036](../docs/adr/0036-the-campaign-in-two-scripts.md)).
- **4 intentos seguidos sin valer paran la campaña:** lo roto es el clúster, no la ejecución.
- **Un solo commit,** fijado con un `git tag`: toda la campaña se mide con el mismo código.
- **Las imágenes, descargadas antes de empezar** en cada nodo: el MTTR mide lo que tarda el pod en arrancar, no en bajar su imagen.
- **Sin producción:** `campaign.py` se niega a medir con ella.

La tasa, 48 páginas por segundo, sale de [la calibración en AKS](../k6/README.es.md#la-calibración). El plan son 117 ejecuciones, 17 h.

## Desde GitHub

La campaña en AKS la lanza [`experiment.yaml`](../.github/workflows/experiment.yaml), a mano. El clúster y Argo CD vienen antes, de [`infra.yaml`](../terraform/README.es.md#una-sesión).

```sh
gh workflow run experiment.yaml -R pgr866/microservices-demo --ref main -f plan=campaign/<plan>.toml -f rounds='[1, 2, 3]' -f revision=<tag>
gh run watch -R pgr866/microservices-demo                    # cómo va; o en la página de Actions, donde se aprueba
```

- **Un job por ronda, uno detrás de otro,** que el autor aprueba al empezar: un job de GitHub dura como mucho 6 h, y una sesión, unas 10. La segunda sesión es `[4, 5]`.
- **Cada job** descarga el código del tag, comprueba que viene de `main`, entra en Azure y en el clúster, baja lo ya medido, hace su ronda, guarda lo medido y enseña el informe en la página de la ejecución.
- **Lo medido se guarda en el almacén del estado de Terraform,** también si la ronda se corta. Sobrevive al clúster: la sesión 2 sigue desde la 1. No van como artefactos de GitHub porque, en un repositorio público, los baja cualquiera.
- **Si falta algo, el job acaba en rojo,** y se ve antes de aprobar el siguiente.

Para tenerlo aquí:

```sh
az storage blob download-batch --account-name <el almacén del estado> --auth-mode login --source tfstate --pattern 'results/<plan>/*' --destination .
```

El nombre del almacén está en `terraform/state.tfbackend`, que escribe `bootstrap.sh`.

## Lo que dio el piloto

47 ejecuciones en 5 h 27 min, en kind, todas válidas. **Dice que los mecanismos de medición funcionan, no cuánto saldrá:** los cinco nodos comparten la CPU del ordenador.

| Hipótesis | Número | Resultado en kind |
|---|---|---|
| **H1** | p95 de B / A y D / C (margen de ±10 %) | 1,00, con 3 min de calentamiento |
| **H2** | Intentos en que el intruso lee los carritos | 40 de 40 en A y C; 0 de 40 en B y D |
| **H3** | Cuántas veces más lento va el testigo con el vecino | A 5,6-8,5; C 3,9-5,6; B y D, ~1 |
| **H4a** | El pod nuevo, listo; el testigo, atendido; compras perdidas | A y B: 3 s; 3,3-4,1 s; 6-8. C y D: 4-5 s; no nota nada; 0 |
| **H4b** | Lo que tarda Kyverno con el pod nuevo | 0 en A y C; ~5 ms en B y D |
| **H4c** | Compras que fallan durante el fallo gris | 100 % en A y B; 81-88 % en C′; 8-12 % en C; 13-16 % en D |

La historia entera, en la [nota del piloto](../docs/notes/pilot.md) y en la [del pipeline](../docs/notes/experiment.md).
