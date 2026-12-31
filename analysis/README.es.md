# El análisis

*[English](README.md)*

Lo que una campaña dice de cada hipótesis, a partir de su `measures.csv`, con los tests que se fijaron antes de medir ([ADR 0032](../docs/adr/0032-the-analysis-of-the-campaign.md) y [0037](../docs/adr/0037-the-analysis-with-scipy.md)).

| Archivo | Qué es |
|---|---|
| [`analysis.py`](analysis.py) | Los tests, el informe y las figuras |
| [`run.sh`](run.sh), [`Dockerfile`](Dockerfile), [`requirements.txt`](requirements.txt) | Cómo se ejecuta: en su propia imagen, con numpy, scipy y matplotlib |
| [`data/pilot/`](data/pilot/report.md) | El piloto y su informe |
| [`data/made-up/`](data/made-up/report.md) | Una campaña de cinco rondas, inventada para que salgan todos los veredictos |

## Ejecutarlo

```sh
analysis/run.sh results/pilot/measures.csv      # escribe en results/pilot/analysis/
analysis/run.sh check                           # para el CI: las campañas de data/ siguen dando el mismo informe
```

Deja `report.md`, con un veredicto para cada comparación, y una figura para cada hipótesis. Para ver cómo es sin ejecutar nada, el [informe del piloto](data/pilot/report.md). En la campaña se ejecuta al acabar cada ronda, con lo que hay hasta entonces.

## De dónde salen los datos

Cada ejecución deja su carpeta, con lo que apuntaron k6, el fallo y Prometheus. [`campaign/results.py`](../campaign/results.py) calcula de ellas cada número (p95, MTTR, CPU por página…) y rehace `measures.csv`: una fila por valor, con su escenario, su ronda y su sesión. `analysis.py` lo lee y, por cada hipótesis:

1. calcula sus **comparaciones**: B / A y D / C para la seguridad, C / A y D / B para la resiliencia, y C / C′ para el circuit breaker;
2. **corrige** los valores p, si hay varias;
3. da un **veredicto** a cada una.

**Infinito no es vacío:** si el testigo no vuelve a ser atendido antes de acabar, su MTTR es infinito, el peor valor posible. Vacío es solo lo que no se midió.

## Los contrastes

**Un contraste (o test estadístico)** es un cálculo que distingue si la diferencia entre dos escenarios viene del escenario o de la casualidad. Supone lo contrario de lo que se quiere demostrar, la **hipótesis nula** (que son iguales), y calcula lo raros que serían entonces los datos: el **valor p**. Si sale por debajo del 5 %, la rechaza.

| Contraste | Dónde | Qué pregunta |
|---|---|---|
| **TOST** | H1 | Si dos escenarios son **prácticamente iguales**: si se diferencian en menos de un 10 % |
| **Mann-Whitney** | H2, H3, H4a, H4c | Si dos escenarios **difieren** |
| **Holm** | Cuando una hipótesis tiene varias comparaciones | No es un contraste: corrige los valores p |

- **TOST.** Hace falta porque no ver diferencia no demuestra que la seguridad cueste poco: puede que falten ejecuciones para verla. Con los cinco cocientes B / A, uno por ronda, comprueba que su intervalo cabe entero entre 0,90 y 1,10.
- **Mann-Whitney.** Ordena las 5 ejecuciones de un escenario y las 5 del otro, sin mirar cuánto valen, así que una rara no lo mueve. Si los dos fueran iguales, la probabilidad de que las 5 de uno quedaran todas a un lado sería del 0,8 % (2 de las 252 formas de repartir 10 valores en dos grupos).
- **Holm.** Cuantas más comparaciones, más fácil es que una salga por casualidad. Con las 4 de H4a, la probabilidad de ver una diferencia que no existe sería del 12 % sin Holm, y del 3 % con él.
- **H4b no tiene contraste:** solo se describe.
- **La ronda es el bloque.** Mide los cuatro escenarios con minutos de diferencia, así que lo que cambia con las horas les afecta por igual.
- **Cuánto difieren** no lo dice p: lo dicen la mediana de cada escenario, y su valor más bajo y más alto.
- **Si los dos factores se mezclan** (si la seguridad cuesta lo mismo con resiliencia que sin ella) se describe con los cocientes de cada ronda. Es un dato para comentar, no una hipótesis.

## Los veredictos

| Veredicto | Qué significa |
|---|---|
| **equivalent** (equivalentes), **inconclusive** (no concluyente), **not equivalent** (no equivalentes) | H1: si la seguridad cuesta menos de un 10 % |
| **differ** (difieren), **not shown** (no demostrado) | Las demás: si dos escenarios difieren |
| **can't be shown with so few** (no se puede demostrar con tan pocas) | Con dos ejecuciones de cada uno, por muy separadas que estén |

**Lo que dice el piloto, con dos rondas** (solo valida el método): la CPU por página es equivalente en los dos pares (B / A 0,98 y D / C 0,965). El p95 no es concluyente: B / A da 1,03 y D / C 1,06, pero su intervalo llega a 1,15. En las demás, los escenarios salen claramente distintos, pero con dos rondas eso pasa por casualidad el 33 % de las veces.

Por qué cada test, con un ejemplo pequeño, en la [nota](../docs/notes/analysis.md).
