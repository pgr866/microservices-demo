# El mesh

*[English](README.md)*

Lo que añade Istio a los cuatro escenarios, igual en todos, para que su coste no se mezcle con el de un factor. Solo la variante A0 va sin él.

| Archivo | Qué es |
|---|---|
| [`kustomization.yaml`](kustomization.yaml) | Etiqueta el namespace, para que cada pod nuevo reciba su proxy |
| [`timeout-catalog.yaml`](timeout-catalog.yaml) | 1 s para cada llamada al catálogo. El proxy se rinde antes que `frontend`, y así el circuit breaker puede contar el fallo |

Lo que vale para todo el mesh está en [`values/istiod-values.yaml`](../../../values/istiod-values.yaml).
