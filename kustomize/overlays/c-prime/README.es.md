# La variante C′

*[English](README.md)*

C sin el circuit breaker. Solo para el fallo gris (E2b): dice lo que aporta el circuit breaker. En el namespace `boutique-c-prime`.

| Archivo | Qué es |
|---|---|
| [`kustomization.yaml`](kustomization.yaml) | La [base](../../base/README.es.md), con [`mesh`](../../components/mesh/README.es.md), [`chaos`](../../components/chaos/README.es.md) y [`resilience`](../../components/resilience/README.es.md). Y el circuit breaker, borrado |
| [`namespace.yaml`](namespace.yaml) | Su namespace. Al borrarlo se borra todo lo que tiene dentro |
