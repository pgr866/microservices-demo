# Kustomize

*[English](README.md)*

[Kustomize](https://kustomize.io/) construye los manifiestos de cada escenario del experimento a partir de una base común, sin plantillas: cada capa es YAML normal, y un `kustomization.yaml` dice qué archivos coger y qué cambiar en ellos. Viene dentro de `kubectl` (`kubectl kustomize`, y `-k` en `apply`, `diff` y `delete`).

## Cómo está organizado

| Ruta | Qué contiene |
|---|---|
| [`base/`](base/kustomization.yaml) | Lo que tienen en común los cuatro escenarios: los 10 servicios y `redis-cart`, cada uno con su Deployment, su Service y su ServiceAccount, y, escrito una sola vez en [`every-pod.yaml`](base/every-pod.yaml), lo que comparten los once pods: el pool de nodos `app`, un usuario que no es root y los mínimos privilegios del contenedor. Sin requests ni limits, que son del factor de seguridad. |
| [`components/images-ghcr`](components/images-ghcr/kustomization.yaml) | La imagen de cada servicio, por el digest que firmó el CD. La coge la base. |
| [`components/mesh`](components/mesh/kustomization.yaml) | Lo que añade el mesh en los cuatro escenarios: el proxy de Istio en cada pod del namespace, y un plazo de 1 s para cada llamada al catálogo. |
| [`components/chaos`](components/chaos/kustomization.yaml) | Lo que deja que Chaos Mesh provoque un fallo en el escenario (E2, E2b): una anotación en su namespace, la misma en los cuatro y en C′. No cambia nada más. |
| [`components/security`](components/security/kustomization.yaml) | El factor de seguridad (B y D): las etiquetas de Pod Security Admission y de Kyverno en el namespace, los requests y limits de cada servicio, seccomp y sin token, las NetworkPolicies, un `LimitRange` y una quota, mTLS `STRICT` y quién puede llamar a cada servicio. |
| [`components/resilience`](components/resilience/kustomization.yaml) | El factor de resiliencia (C y D): dos réplicas de los diez servicios que no guardan estado, repartidas por los nodos, con una pausa antes de parar y una startup probe; un PDB para cada uno; el circuit breaker del catálogo. |
| [`policies/`](policies/kustomization.yaml) | Lo que el factor de seguridad instala una sola vez para todo el clúster, con Kyverno: sus tres políticas, que actúan sobre los namespaces que etiqueta `components/security`. |
| [`overlays/`](overlays/README.es.md) | Uno por escenario, cada uno en un namespace que crea él: `a`, `b`, `c` y `d`, y las variantes `a0` (A sin el mesh, para la prueba de rendimiento) y `c-prime` (C sin el circuit breaker, para el fallo gris). Y dos que nunca se miden: `production` y `staging`, el staging del CD. |

| Overlay | Namespace | Componentes |
|---|---|---|
| [`a`](overlays/a/kustomization.yaml) | `boutique-a` | mesh, chaos |
| [`b`](overlays/b/kustomization.yaml) | `boutique-b` | mesh, chaos, security |
| [`c`](overlays/c/kustomization.yaml) | `boutique-c` | mesh, chaos, resilience |
| [`d`](overlays/d/kustomization.yaml) | `boutique-d` | mesh, chaos, security, resilience |
| [`a0`](overlays/a0/kustomization.yaml) | `boutique-a0` | ninguno |
| [`c-prime`](overlays/c-prime/kustomization.yaml) | `boutique-c-prime` | mesh, chaos, resilience, sin el circuit breaker |

**Producción** ([`production`](overlays/production/kustomization.yaml), en `boutique-production`) es todas las medidas del proyecto en uso a la vez: D sin `chaos`, y con la [entrada pública](../entrance/README.es.md), el autoescalador de `frontend` y un circuit breaker para cada servicio ([ADR 0040](../docs/adr/0040-production-is-a-scenario-of-its-own.md)).

**El staging del CD** ([`staging`](overlays/staging/kustomization.yaml), en `boutique-staging`) es B sin `chaos`, y con la prueba de la tienda ([`e2e/`](../e2e/README.es.md)) como un hook de Argo CD: un Job que ejecuta cuando todo está sincronizado y sano, y cuyo final es el de la sincronización ([ADR 0030](../docs/adr/0030-the-staging-and-the-way-into-the-cluster.md)). Reserva menos CPU que B, para caber al lado de producción.

Lo que vale para todo el mesh (sin reintentos, 1 s para abrir una conexión, la imagen y los recursos del proxy) está en los ajustes de `istiod` ([`values/istiod-values.yaml`](../values/istiod-values.yaml)), no aquí; las políticas de Kyverno son para todo el clúster y se instalan una sola vez ([`policies/`](policies/kyverno-policies.yaml)).

## Cómo se juntan las piezas

Un **componente** es un conjunto de cambios que se reutiliza, objetos que añadir y parches que aplicar, y que un overlay coge; no se puede construir solo. Un **overlay** coge la base, crea su namespace y enumera sus componentes. Kustomize junta primero los `resources` (la base y el namespace), después aplica cada componente en el orden de la lista, cada uno a todo lo reunido hasta entonces, y al final los campos propios del overlay: sus parches y su namespace. Un componente solo ve lo que vino antes que él: un parche que borra el circuit breaker falla en un componente puesto antes que `resilience`, y funciona en el overlay de C′. Los dos factores tocan campos distintos, así que su orden no cambia el resultado.

`namespace:` pone el namespace de cada objeto, y le da ese nombre a un objeto Namespace, pero nunca cambia un nombre escrito dentro de un campo: el host de un VirtualService, quien llama en una `AuthorizationPolicy`, el namespace que elige una NetworkPolicy. Por eso ningún archivo de la base ni de los componentes escribe el nombre de un namespace: Istio lee los nombres cortos (`productcatalogservice`, `serviceAccounts: [frontend]`) en el namespace de la regla, y un nombre completo haría que todos los escenarios apuntaran a un solo namespace (fallos 24 y 28 del [catálogo de fallos](../docs/fault-catalog.md)).

Las reglas de los overlays (fallos 25 a 31):

- Ninguna etiqueta en un selector: el namespace ya distingue los escenarios.
- Cada parche nombra su objeto dentro del parche, y así el resultado falla si no existe. Un parche para todos los Deployments usa un `target` solo por tipo, y solo si lo necesitan todos (la parte de los pods de la seguridad, el pool `app` de la base); uno para todos menos uno dice la excepción en el target, como `labelSelector: app!=redis-cart` para las dos réplicas.
- Ningún nombre de namespace dentro de un objeto. El único está en los circuit breakers de producción, que son para todos los servicios de su namespace.
- Un ensayo en el servidor (dry run) antes de cada aplicación a mano, y solo Argo CD, o `kubectl apply -k`, escribe un escenario: los dos quitan únicamente los campos que pusieron ellos, y un campo escrito con `replace`, `edit` o `set` se queda cuando git ya no lo tiene, sin ninguna diferencia que lo enseñe y con la aplicación `Synced` (fallos 31 y 43). Para devolver un escenario a lo que dice git, se borra y se vuelve a aplicar.
- El CI comprueba lo que genera cada overlay, no solo que se construya.

## Un escenario nuevo

Un overlay nuevo va en las listas `holds` de [`ci/check.sh`](../ci/check.sh), con lo que tiene que tener, y es una línea más en la lista del ApplicationSet de Argo CD ([`argocd/scenarios`](../argocd/scenarios/templates/scenarios.yaml)), que lo despliega desde cero, con el mesh y las políticas que necesita ya puestos ([`argocd/README.es.md`](../argocd/README.es.md#un-escenario)):

```sh
python3 argocd/scenario.py up boutique-b
python3 argocd/scenario.py down boutique-b
```

Cada overlay crea su namespace, con las etiquetas que le dan sus componentes, y se va con el namespace: también los pods de prueba que se aplicaron aparte.

## Verlo antes de aplicarlo

```sh
kubectl kustomize kustomize/overlays/d                          # lo que genera; el clúster no interviene
kubectl diff -k kustomize/overlays/d                            # lo que cambiaría en su namespace, campo a campo
kubectl apply --dry-run=server -k kustomize/overlays/d          # lo que rechazaría el API server
```

La base no pone ningún namespace, así que `-n` elige a dónde va; cada overlay pone el suyo. `kubectl diff` le pregunta al API server qué haría `apply`, así que también enseña lo que rechazaría la admisión, y no imprime nada cuando el namespace ya tiene exactamente lo que genera el overlay. Tampoco imprime nada de un campo que no está en git y se escribió con `kubectl replace`, `edit` o `set`, que se queda ahí (fallo 31).

Kustomize no dice nada de un cambio que no coincide con nada, o que coincide con más de lo que se quería: una entrada de `images` con un nombre que no tiene ningún contenedor, un parche cuyo `target` no elige ningún objeto, o uno que elige uno de más, como `redis-cart` en un parche de réplicas por tipo (fallo 30). Un parche que nombra su objeto dentro hace fallar el resultado cuando ese objeto no existe. Y `kubectl apply` no es una transacción: una etiqueta añadida a los selectores hace que se rechacen todos los Deployments y se cambien todos los Services, y la tienda se cae (fallos 25 a 27; [`docs/notas/kustomize.md`](../docs/notas/kustomize.md), [`docs/notas/scenarios.md`](../docs/notas/scenarios.md)).

## Pools de nodos

La tienda corre en el pool de nodos `app`, en kind ([`kind/cluster.yaml`](../kind/cluster.yaml)) y en AKS (Tarea 7): sus nodos llevan la etiqueta `pool=app` y el taint `pool=app:NoSchedule`, que deja fuera a cualquier otro pod. [`base/every-pod.yaml`](base/every-pod.yaml) le da a cada Deployment de la base la toleration de ese taint, con su valor, y un `nodeSelector` con la etiqueta: la toleration solo deja entrar a un pod, y ella sola dejó 2 de los 11 pods en el nodo de las herramientas (fallo 32 del [catálogo de fallos](../docs/fault-catalog.md)). Los overlays las heredan; con dos réplicas, el reparto del factor de resiliencia solo cuenta los dos nodos de `app`, una réplica en cada uno.

## Imágenes

La base nombra cada imagen (`boutique/<servicio>`), y un componente que coge ella, [`components/images-ghcr`](components/images-ghcr/README.es.md), apunta las diez al registro de GitHub, por el digest que firmó el CD: lo mismo en kind y en AKS, escrito por [`ci/publish.sh`](../ci/publish.sh) después de firmarlas, en la pull request del CD. Los overlays nunca ponen imágenes, así que los escenarios no pueden correr versiones distintas. La imagen de `redis-cart` está fijada por digest en [`base/cartservice.yaml`](base/cartservice.yaml) tal como viene de su origen, Docker Hub, igual que en `compose.yaml`; el mismo componente la apunta a la copia que guarda el CD ([`ci/mirrors.txt`](../ci/mirrors.txt)).

## CI

El job `platform` de [`ci.yaml`](../.github/workflows/ci.yaml), en cada pull request y sin clúster ([`ci/README.es.md`](../ci/README.es.md)):

- **El resultado:** todas las carpetas de aquí, y que cada escenario tiene lo que ponen sus factores, y ningún otro lo tiene (`holds`, en [`ci/check.sh`](../ci/check.sh)): el mesh, el plazo del catálogo, la seguridad, las dos réplicas, el circuit breaker, el autoescalador.
- **Los objetos:** cada campo contra el esquema de su tipo, también los de Istio y Kyverno; las malas prácticas que conoce `kube-linter`, menos las que están a propósito; y las políticas de [`policies/`](policies/README.es.md) sobre cada escenario.
