# La campaña

*[English](README.md)*

Todos los experimentos, en todos los escenarios, varias veces, con una sola orden. Una ejecución es [`k6/run.sh`](../k6/README.es.md); aquí está lo que la rodea: qué ejecuciones hay y en qué orden, y si cada una vale. Lo que midió el piloto en kind está en la [nota](../docs/notas/pilot.md).

| Archivo | Qué es |
|---|---|
| [`campaign.toml`](campaign.toml) | El plan de la campaña: qué experimentos, en qué escenarios, cuántas rondas, a qué tasa |
| [`pilot.toml`](pilot.toml) | El del piloto, en kind |
| [`campaign.py`](campaign.py) | Recorre un plan. Para cada ejecución: despliega el escenario, hace el experimento, borra el escenario y repite la ejecución si no vale |
| [`results.py`](results.py) | Dice si cada ejecución vale y cuáles son sus números |
| [`lab/short.toml`](lab/short.toml), [`lab/aks.toml`](lab/aks.toml) | Dos planes cortos, para después de un cambio que podría mover una medida: en kind (~23 min) y en AKS (~55 min) |

## Ejecutarla

Con Argo CD en el commit de esta copia del repositorio ([`argocd/README.es.md`](../argocd/README.es.md#otra-revisión)):

```sh
python3 campaign/campaign.py plan campaign/pilot.toml       # el orden y cuánto tarda; no ejecuta nada
python3 campaign/campaign.py run campaign/pilot.toml        # toda, o lo que falte
python3 campaign/campaign.py index campaign/pilot.toml      # una fila para cada ejecución, y lo que falta
analysis/run.sh results/pilot/measures.csv                  # lo que dice de cada hipótesis
```

**Se puede parar en cualquier momento.** La misma orden sigue con lo que falta: lo hecho es lo que hay en `results/<plan>/`.

**Una campaña es un commit.** Mientras corre, no hagas push a la rama que lee Argo CD ni cambies esta copia del repositorio.

**Una parte:** `--session 1`, `--round 2` o `--run r1-e2-a`.

**En kind,** deja el ordenador enchufado y solo, y míralo antes ([`kind/README.es.md`](../kind/README.es.md#antes-de-medir)): nada se da cuenta de que estaba ocupado.

## El plan

El único sitio que dice qué se ejecuta. Una ronda es cada experimento una vez en cada uno de sus escenarios; `sessions = [3, 2]` son tres rondas en la primera sesión y dos en la segunda. El orden sale de `seed`, y cada segunda ronda va al revés ([ADR 0011](../docs/adr/0011-order-and-repetition-of-the-runs.md)). `[reference]` es el escenario A sin ningún fallo, una y otra vez, para ver qué hacen las horas.

El de la campaña lleva la tasa de la calibración en AKS ([ADR 0006](../docs/adr/0006-calibration-of-the-rate.md) y [0043](../docs/adr/0043-the-rate-and-the-limits-of-the-campaign.md)), los escalones de E1 a la mitad, una vez y una vez y media esa tasa ([ADR 0012](../docs/adr/0012-what-e1-compares.md)), y un calentamiento de 3 min ([ADR 0013](../docs/adr/0013-the-warm-up.md)).

## Lo que deja

En `results/<plan>/`, una carpeta para cada intento, también los que no valen, y:

- **`index.csv`:** una fila para cada intento: `valid` (vale), `not valid` (no vale), con el motivo, `cut` (cortada) o `missing` (falta). Una ejecución solo se repite por un motivo del [ADR 0036](../docs/adr/0036-the-campaign-in-two-scripts.md), nunca por su número, y tres veces como mucho.
- **`measures.csv`:** todos los números de las ejecuciones que valen, que es lo que lee el análisis. `inf` es un número peor que cualquiera que se pudiera medir; vacío, uno que falta.

## Desde GitHub

La campaña en AKS se lanza desde GitHub, un job para cada ronda ([la nota](../docs/notas/experiment.md)). El clúster y Argo CD vienen antes, de [`infra.yaml`](../.github/workflows/infra.yaml).

```sh
gh workflow run experiment.yaml -R pgr866/microservices-demo --ref main -f plan=campaign/<plan>.toml -f rounds='[1, 2, 3]' -f revision=<tag>
```

El autor aprueba cada ronda cuando empieza; la segunda sesión es `[4, 5]`. Lo medido se guarda en el almacén del estado de Terraform, y cada ronda enseña su informe en la página de la ejecución. Para tenerlo aquí:

```sh
az storage blob download-batch --account-name <el almacén del estado> --auth-mode login --source tfstate --pattern 'results/<plan>/*' --destination .
```
