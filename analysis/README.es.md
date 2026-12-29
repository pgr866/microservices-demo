# El análisis

*[English](README.md)*

Lo que una campaña dice de cada hipótesis, a partir de su `measures.csv`, con los tests que se fijaron antes de medir ([ADR 0032](../docs/adr/0032-the-analysis-of-the-campaign.md) y [0037](../docs/adr/0037-the-analysis-with-scipy.md)). Por qué cada test, y qué dice el piloto, está en la [nota](../docs/notas/analysis.md).

```bash
analysis/run.sh results/pilot/measures.csv      # escribe en results/pilot/analysis/
analysis/run.sh check                           # para el CI: las campañas de data/ siguen dando el mismo informe
```

Deja `report.md`, con un veredicto para cada comparación, y una figura para cada hipótesis.

| Archivo | Qué es |
|---|---|
| [`analysis.py`](analysis.py) | Los tests, el informe y las figuras |
| [`run.sh`](run.sh), [`Dockerfile`](Dockerfile), [`requirements.txt`](requirements.txt) | Cómo se ejecuta: en su propia imagen, con numpy, scipy y matplotlib |
| [`data/pilot/`](data/pilot/report.md) | El piloto y su informe |
| [`data/made-up/`](data/made-up/report.md) | Una campaña de cinco rondas, inventada para que salgan todos los veredictos |

## Los veredictos

| Veredicto | Qué significa |
|---|---|
| **equivalent** (equivalentes), **inconclusive** (no concluyente), **not equivalent** (no equivalentes) | H1: si la seguridad cuesta menos de un 10 % |
| **differ** (difieren), **not shown** (no demostrado) | Las demás: si dos escenarios difieren |
| **can't be shown with so few** (no se puede demostrar con tan pocas) | Con dos ejecuciones de cada uno, por muy separadas que estén |
