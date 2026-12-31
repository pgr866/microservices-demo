# Kustomize: los escenarios

*[English](README.md)*

[Kustomize](https://kustomize.io/) construye el YAML de cada escenario a partir de ficheros YAML normales y una lista de cambios sobre ellos (añadir, quitar o modificar campos), sin plantillas con huecos que rellenar. Viene dentro de `kubectl`.

## Cómo funciona

- **Base** ([`base/`](base/kustomization.yaml)): lo común a todos los escenarios, los 10 servicios y Redis.
- **Componente** ([`components/`](components)): una pieza reutilizable que varios escenarios incluyen: objetos que añadir y parches que aplicar. No se puede construir solo.
- **Overlay** ([`overlays/`](overlays)): la carpeta que construye un escenario. Coge la base, su lista de componentes y su namespace, que crea él mismo.
- **Parche:** cambia objetos que ya existen, y su **target** dice a cuáles (por tipo, nombre o etiquetas).
- **Render:** el YAML final. `kubectl kustomize <carpeta>` lo enseña, y `kubectl apply -k <carpeta>` lo aplica.

**El orden de montaje:** primero los `resources` (la base y el namespace), luego cada componente en el orden de la lista, y al final los parches del overlay. Un componente solo ve lo que vino antes que él: por eso C′ borra el circuit breaker en el parche de su overlay, que va al final.

## Los escenarios

**Solo cambia la lista de componentes.** Cada factor añade exactamente lo mismo en sus dos pares (de A a B igual que de C a D); si no, la comparación no mediría solo el factor. Seguridad y resiliencia tocan campos distintos, así que D sale igual en cualquier orden.

| Overlay | Namespace | `mesh` | `chaos` | `security` | `resilience` |
|---|---|---|---|---|---|
| [`a`](overlays/a/kustomization.yaml), la base | `boutique-a` | sí | sí | | |
| [`b`](overlays/b/kustomization.yaml), seguridad | `boutique-b` | sí | sí | **sí** | |
| [`c`](overlays/c/kustomization.yaml), resiliencia | `boutique-c` | sí | sí | | **sí** |
| [`d`](overlays/d/kustomization.yaml), las dos | `boutique-d` | sí | sí | **sí** | **sí** |
| [`a0`](overlays/a0/kustomization.yaml), A sin mesh (solo E1) | `boutique-a0` | | | | |
| [`c-prime`](overlays/c-prime/kustomization.yaml), C sin circuit breaker (solo E2b) | `boutique-c-prime` | sí | sí | | sí, con el circuit breaker borrado |

Y dos que nunca se miden:

- [`production`](overlays/production/kustomization.yaml): todas las medidas en uso a la vez. D sin `chaos`, con la [entrada pública](../entrance/README.es.md), el [autoescalador](../argocd/README.es.md#el-autoescalador) y un circuit breaker en cada servicio ([ADR 0040](../docs/adr/0040-production-is-a-scenario-of-its-own.md)).
- [`staging`](overlays/staging/kustomization.yaml): B sin `chaos` y con las imágenes nuevas del CD, para probarlas antes de desplegarlas. En cuanto está sano, Argo CD lanza dentro las pruebas de la tienda ([`e2e/`](../e2e/README.es.md)). Cada app reserva solo 10m, para caber al lado de producción ([ADR 0030](../docs/adr/0030-the-staging-and-the-way-into-the-cluster.md)).

### Los componentes

| Componente | Qué añade |
|---|---|
| [`images-ghcr`](components/images-ghcr/kustomization.yaml) | Las imágenes firmadas por el CD, por digest, las mismas en kind y en AKS; la de Redis es la copia que guarda el CD ([`ci/mirrors.txt`](../ci/mirrors.txt)). Lo incluye la base, así que ningún escenario puede llevar otra versión. Solo lo cambia la pull request del CD |
| [`mesh`](components/mesh/kustomization.yaml) | La etiqueta con la que Istio mete su proxy en cada pod, y el plazo de 1 s de cada llamada al catálogo ([Istio](../values/README.es.md#istio-el-mesh)) |
| [`chaos`](components/chaos/kustomization.yaml) | La anotación que abre el namespace a Chaos Mesh. No cambia nada más |
| [`security`](components/security/README.es.md) | El factor de seguridad |
| [`resilience`](components/resilience/README.es.md) | El factor de resiliencia |

Las políticas de Kyverno no van en ningún escenario: son para todo el clúster y se instalan una vez ([`policies/`](policies/README.es.md)).

## Lo que hay en la base

Cada servicio tiene tres objetos en su fichero: Deployment, Service y ServiceAccount. Lo que comparten los 11 pods se escribe una sola vez, en [`every-pod.yaml`](base/every-pod.yaml).

- **Pod:** la unidad mínima, uno o más contenedores con una IP compartida. Es efímero: si se borra, se crea otro con otra IP; si solo muere su contenedor, se reinicia en el mismo pod.
- **Deployment:** declara cuántas réplicas y con qué plantilla. Crea un **ReplicaSet** por cada versión, que mantiene vivas esas réplicas: si muere un pod, crea otro al instante.
- **Rollout:** al cambiar la plantilla, un ReplicaSet nuevo va abriendo réplicas mientras el antiguo las cierra. Con 1 réplica, el viejo no para hasta que el nuevo está listo.
- **Service:** la IP y el nombre fijos con los que se llama al servicio ([cómo](../values/README.es.md#cilium-la-red)).
- **ServiceAccount:** la identidad del pod. Cada servicio usa la suya, para distinguirlo en su certificado del mesh y en las reglas de quién llama a quién.
- **Probes:** la comprobación que hace el kubelet cada 10 s, la llamada de salud de gRPC (en `frontend`, `/_healthz`; en Redis, una conexión). Tras 3 fallos seguidos:
  - la **readiness** saca el pod de su Service: deja de recibir tráfico sin reiniciarse, y vuelve si se recupera;
  - la **liveness** reinicia el contenedor dentro del mismo pod.
  - `cartservice` y `adservice` tienen 3 s para contestar en vez de 1, porque .NET y Java arrancan lentos (fallo 2).
- **Privilegios mínimos, en todos los escenarios:** sin root (`runAsNonRoot`), sin poder escalar (`allowPrivilegeEscalation: false`), sin capacidades de Linux (`drop: [ALL]`) y con el sistema de archivos de solo lectura.
- **El pool `app`:** el `nodeSelector` y la toleration que encierran la tienda en sus nodos ([por qué los dos](../kind/README.es.md#cómo-se-elige-el-nodo-de-un-pod)).
- **Sin requests ni limits,** que son del factor de seguridad. Sin eso, el experimento del vecino ruidoso no tendría sentido.
- **Redis** guarda los carritos en memoria, con un tope de 200 MB por debajo del límite de su contenedor: al llenarse descarta los que llevan más tiempo sin usarse, en vez de que el kernel lo mate. Caducan a las 48 h.

## Verlo antes de aplicarlo

```sh
kubectl kustomize kustomize/overlays/d                          # qué genera; el clúster no interviene
kubectl apply --dry-run=server -k kustomize/overlays/d          # si el API server lo aceptaría, sin aplicarlo
kubectl diff -k kustomize/overlays/d                            # qué cambiaría en el clúster, campo a campo
```

Los dos últimos necesitan que el namespace exista. En un escenario que desplegó Argo CD, `diff` enseña siempre su anotación (`argocd.argoproj.io/tracking-id`), que no está en git: eso no es un cambio.

**Lo que distingue a dos escenarios,** que es la mejor forma de ver un factor entero (aquí, el de resiliencia):

```sh
diff <(kubectl kustomize kustomize/overlays/a) <(kubectl kustomize kustomize/overlays/c)
```

## Desplegarlo

Lo hace Argo CD cuando se lo pide `scenario.py`, desde cero y con lo que hay en `main` ([más](../argocd/README.es.md#un-escenario)):

```sh
python3 argocd/scenario.py up boutique-d
kubectl get all -n boutique-d                                   # lo que hay
kubectl port-forward -n boutique-d svc/frontend 8082:80         # la tienda, en http://localhost:8082
python3 argocd/scenario.py down boutique-d
```

Sin Argo CD, la base sola, sin ningún factor. Cada overlay pone su namespace, pero la base no: lo elige `-n`.

```sh
kubectl create namespace boutique
kubectl apply -k kustomize/base -n boutique
kubectl delete namespace boutique
```

**Lo cambiado a mano no siempre se deshace.** `kubectl apply` solo controla los campos que escribe el YAML: uno cambiado con `edit`, `set` o `replace` que git no escribe se queda en el clúster, y ni `diff` lo enseña ni Argo CD deja de decir `Synced` (fallos 31 y 43). Para volver a lo que dice git, se borra el escenario y se despliega otra vez.

## Trampas silenciosas

- **Un cambio que no encuentra su objeto no hace nada, y no avisa:** una imagen o un `target` mal escritos. La única pista es un `diff` vacío. Por eso cada parche nombra su objeto dentro: así, si no existe, falla (fallos 25 y 26).
- **Un contenedor mal escrito en un parche añade otro contenedor,** sin imagen, porque Kustomize los junta por nombre. Este sí lo rechaza el API server.
- **Un parche para «todos los Deployments» también llega a Redis:** con 2 réplicas habría dos Redis con carritos distintos. Por eso el de las réplicas lo excluye con `labelSelector: app!=redis-cart` (fallo 30).
- **Nombres cortos en las reglas de Istio:** `namespace:` pone el namespace de cada objeto, pero no cambia los nombres escritos dentro. Con un nombre completo, la regla de todos los escenarios apuntaría a uno solo. Con el corto (`productcatalogservice`), el mismo fichero vale en todos (fallos 24 y 28). La única excepción son los circuit breakers de producción, que valen para todos los servicios de su namespace.
- **Ninguna etiqueta de más en los selectores:** no hace falta, porque el namespace ya separa los escenarios. Y `kubectl apply` no es todo o nada: el API server rechaza los Deployments, pero sí cambia los Services, y la tienda se cae (fallos 25 a 27).

Como Kustomize no avisa, lo mira el CI sin clúster: una lista corta en [`ci/check.sh`](../ci/check.sh) (`holds`) dice qué tiene que llevar cada escenario, y que ninguno más lo lleve. El resto lo miran los esquemas, `kube-linter` y Kyverno ([`ci/`](../ci/README.es.md#las-comprobaciones-de-la-plataforma)). Un puerto mal puesto en una NetworkPolicy solo se ve en un clúster.

## Un escenario nuevo

1. Una carpeta en `overlays/`, que crea su namespace, con las etiquetas que le ponen sus componentes. Al borrar el escenario se va con él todo lo que haya dentro, también los pods de prueba creados a mano.
2. Lo que tiene que llevar, en las listas `holds` de [`ci/check.sh`](../ci/check.sh).
3. Una línea en la lista de Argo CD ([`scenarios.yaml`](../argocd/scenarios/templates/scenarios.yaml)).

Los fallos de los que se habla aquí, con su número, están en el [catálogo](../docs/fault-catalog.md); las pruebas, en las notas de [Kustomize](../docs/notes/kustomize.md) y de [los escenarios](../docs/notes/scenarios.md).
