# Los escenarios

*[English](README.md)*

Una carpeta para cada tienda que se puede desplegar. Cada una coge la [base](../base/README.es.md) y los [componentes](../components/README.es.md) que dice, y crea su namespace. Cómo desplegar una: [`argocd/`](../../argocd/README.es.md#un-escenario).

| Carpeta | Qué es |
|---|---|
| [`a/`](a/README.es.md) | El escenario A: ningún factor |
| [`b/`](b/README.es.md) | El escenario B: el factor de seguridad |
| [`c/`](c/README.es.md) | El escenario C: el factor de resiliencia |
| [`d/`](d/README.es.md) | El escenario D: los dos factores |
| [`a0/`](a0/README.es.md) | A sin el mesh. Solo para la prueba de rendimiento (E1): dice lo que cuesta el propio mesh |
| [`c-prime/`](c-prime/README.es.md) | C sin el circuit breaker. Solo para el fallo gris (E2b): dice lo que aporta el circuit breaker |
| [`production/`](production/README.es.md) | Todas las medidas en uso a la vez. Nunca se mide |
| [`staging/`](staging/README.es.md) | Donde el CD prueba sus imágenes nuevas. Nunca se mide |
