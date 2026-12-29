# Las campañas que el CI vuelve a analizar

*[English](README.md)*

`analysis/run.sh check` vuelve a analizar estas dos en cada pull request, y falla si cambia su informe: un cambio en el análisis no puede mover un veredicto sin que se vea.

| Carpeta | Qué es |
|---|---|
| [`pilot/`](pilot/README.es.md) | El piloto, medido en kind: dos rondas |
| [`made-up/`](made-up/README.es.md) | Una campaña de cinco rondas que nadie midió, inventada para que salgan todos los veredictos |
