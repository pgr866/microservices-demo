# Producción

*[English](README.md)*

Todas las medidas del proyecto en uso a la vez, en el namespace `boutique-production`: el escenario D sin Chaos Mesh, y con lo que solo tiene sentido con usuarios de verdad. Nunca se mide. Cómo tenerla: [`argocd/`](../../../argocd/README.es.md#producción).

| Archivo | Qué es |
|---|---|
| [`kustomization.yaml`](kustomization.yaml) | La base, los componentes `mesh`, `security` y `resilience`, y los archivos de aquí |
| [`namespace.yaml`](namespace.yaml) | Su namespace. Al borrarlo se borra todo lo que tiene dentro |
| [`autoscaler.yaml`](autoscaler.yaml) | El autoescalador de `frontend`: de 2 a 4 pods, según la CPU de la app |
| [`circuit-breakers.yaml`](circuit-breakers.yaml) | Un circuit breaker para cada servicio, y no solo para el catálogo |
| [`reference-grant.yaml`](reference-grant.yaml) | Deja que la [entrada pública](../../../entrance/README.es.md), que está en otro namespace, llegue a `frontend` |
