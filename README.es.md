# Seguridad y resiliencia de microservicios en Kubernetes

*[English](README.md)*

El repositorio de un trabajo de fin de máster: mide lo que cuestan la seguridad y la resiliencia, y lo que dan, en una tienda de microservicios en Kubernetes: rendimiento, aislamiento y recuperación ante fallos.

El sistema bajo prueba es un fork de [Online Boutique](https://github.com/GoogleCloudPlatform/microservices-demo), la demo de Google de una tienda en línea, donde los usuarios ven productos, los meten en el carrito y los compran.

## Arquitectura

**Online Boutique** se compone de 10 microservicios escritos en distintos
lenguajes que hablan entre sí por gRPC.

```mermaid
flowchart TD
    frontend --> adservice
    frontend --> recommendationservice
    frontend --> productcatalogservice
    frontend --> cartservice
    frontend --> shippingservice
    frontend --> currencyservice
    frontend --> checkoutservice
    recommendationservice --> productcatalogservice
    checkoutservice --> productcatalogservice
    checkoutservice --> cartservice
    checkoutservice --> shippingservice
    checkoutservice --> currencyservice
    checkoutservice --> paymentservice
    checkoutservice --> emailservice
    cartservice --> redis[(redis-cart)]
```

Las **descripciones de Protocol Buffers** están en la [carpeta `./protos`](/protos/README.es.md).

| Servicio | Lenguaje | Descripción |
| --- | --- | --- |
| [frontend](/src/frontend/README.es.md) | Go | Un servidor HTTP que sirve la web. No pide registrarse ni entrar, y genera un identificador de sesión para cada usuario. |
| [cartservice](/src/cartservice/README.es.md) | C# | Guarda en Redis los productos del carrito del usuario y los devuelve. |
| [productcatalogservice](/src/productcatalogservice/README.es.md) | Go | Da la lista de productos de un archivo JSON, y permite buscarlos y pedir uno. |
| [currencyservice](/src/currencyservice/README.es.md) | Node.js | Convierte una cantidad de dinero a otra moneda. Usa valores reales del Banco Central Europeo. Es el servicio con más peticiones por segundo. |
| [paymentservice](/src/paymentservice/README.es.md) | Node.js | Cobra en la tarjeta indicada (de mentira) la cantidad indicada y devuelve un identificador de la transacción. |
| [shippingservice](/src/shippingservice/README.es.md) | Go | Calcula el precio del envío según el carrito. Envía los productos a la dirección indicada (de mentira). |
| [emailservice](/src/emailservice/README.es.md) | Python | Envía a los usuarios un correo que confirma el pedido (de mentira). |
| [checkoutservice](/src/checkoutservice/README.es.md) | Go | Recoge el carrito del usuario, prepara el pedido y coordina el pago, el envío y el correo de aviso. |
| [recommendationservice](/src/recommendationservice/README.es.md) | Python | Recomienda otros productos según lo que hay en el carrito. |
| [adservice](/src/adservice/README.es.md) | Java | Da anuncios de texto según unas palabras de contexto. |

## Capturas

| Portada | Página de un producto |
| --- | --- |
| [![Captura de la tienda: portada](/docs/img/home.webp)](/docs/img/home.webp) | [![Captura de la tienda: página de un producto](/docs/img/product.webp)](/docs/img/product.webp) |
| **Carrito vacío** | **Carrito y compra** |
| [![Captura de la tienda: carrito vacío](/docs/img/cart-empty.webp)](/docs/img/cart-empty.webp) | [![Captura de la tienda: carrito y compra](/docs/img/cart.webp)](/docs/img/cart.webp) |
| **Pedido hecho** | **Página de error** |
| [![Captura de la tienda: pedido hecho](/docs/img/order.webp)](/docs/img/order.webp) | [![Captura de la tienda: página de error](/docs/img/error.webp)](/docs/img/error.webp) |

## El experimento

**Se compara la misma tienda en cuatro versiones,** los escenarios. Cada factor se pone o se quita entero, y todo lo demás es igual: las imágenes, la carga y las máquinas.

| | Sin resiliencia | Con resiliencia |
|---|---|---|
| **Sin seguridad** | **A**, la base | **C** |
| **Con seguridad** | **B** | **D**, las dos |

Hay dos variantes de apoyo: **A0** es A sin mesh, para aislar su coste, y **C′** es C sin circuit breaker, para aislar lo que aporta.

| | En los cuatro | [Seguridad](/kustomize/components/security/README.es.md) (B y D) | [Resiliencia](/kustomize/components/resilience/README.es.md) (C y D) |
|---|---|---|---|
| **Dónde corre** | 10 servicios y Redis, en las máquinas del pool `app` | | 2 réplicas de cada servicio (menos Redis), repartidas por nodo, y PDB |
| **Ciclo de vida** | Las probes | | Una pausa de 5 s antes de parar, y `startupProbe` cada segundo |
| **Recursos** | La tienda, sin reservas ni límites | requests y limits, `LimitRange` y `ResourceQuota` | |
| **Mesh** | Istio, sin reintentos y con 1 s por llamada al catálogo | mTLS `STRICT` y `AuthorizationPolicy` | Circuit breaker del catálogo |
| **Admisión y red** | Red abierta | NetworkPolicy, Pod Security `restricted`, seccomp, sin token de la API y Kyverno | |

**Las hipótesis,** lo que se quiere demostrar:

- **H1, la seguridad sale barata:** B y D no son más lentos ni gastan más CPU que A y C. Se mide con el **p95** (el tiempo por debajo del cual queda el 95 % de las páginas) y con la CPU por página, y la diferencia tiene que quedar dentro de ±10 %.
- **H2, la seguridad frena al intruso:** un pod sin permiso que intenta leer los carritos de Redis lo consigue en A y C, pero nunca en B y D. Es el **movimiento lateral**: saltar desde un pod comprometido a otro servicio.
- **H3, los límites protegen del vecino ruidoso:** cuando otro pod acapara la CPU del nodo, el usuario apenas lo nota en B y D, y sí en A y C.
- **H4, la recuperación ante fallos,** medida con el **MTTR** (*Mean Time to Repair*):
  - **H4a:** con resiliencia, el usuario se recupera antes y le fallan menos compras.
  - **H4b:** la seguridad puede alargar la recuperación, porque un pod nuevo pasa por más pasos al crearse. Se mide, no se da por nulo.
  - **H4c:** el circuit breaker reduce los errores de un **fallo gris** (una réplica que falla ante el usuario, pero Kubernetes la ve sana). Se compara C con C′, que solo se diferencian en él.

**Los experimentos,** que las ponen a prueba:

| | Qué se hace | Dónde se cuenta |
|---|---|---|
| **E1**, rendimiento (H1) | Tres escalones de carga, sin fallos: la mitad, una vez y una vez y media la tasa de la campaña | [`k6/`](/k6/README.es.md) |
| **E2**, caída de un pod (H4a y H4b) | Se mata un pod del catálogo mientras un usuario compra | [`chaos/`](/chaos/README.es.md) |
| **E2b**, fallo gris (H4c) | Una réplica del catálogo deja de contestar durante 90 s y sigue pasando sus probes | [`chaos/`](/chaos/README.es.md) |
| **E3**, aislamiento (H2 y H3) | Un intruso intenta leer los carritos, y un vecino ruidoso ocupa la CPU de un nodo durante 2 min | [`isolation/`](/isolation/README.es.md) |

Lo que ve el usuario lo mide el **testigo**: cada 0,5 s empieza un usuario simulado nuevo, que hace una compra y apunta cada página. Lo que dio el piloto en kind está en [`campaign/`](/campaign/README.es.md#lo-que-dio-el-piloto).

## Por dónde leer

Cada carpeta explica su tecnología, cómo se usa aquí y las órdenes para probarla. En este orden, cada una solo necesita las anteriores:

| | Carpeta | Qué se aprende |
|---|---|---|
| 1 | [`kind/`](/kind/README.es.md) | Levantar el clúster, las piezas de Kubernetes, los pools de nodos y mirar qué pasa |
| 2 | [`values/`](/values/README.es.md) | La red (Cilium) y el mesh (Istio), con los ajustes de cada herramienta |
| 3 | [`kustomize/`](/kustomize/README.es.md) | Cómo salen los escenarios de una base común |
| 4 | [`security`](/kustomize/components/security/README.es.md), [`policies`](/kustomize/policies/README.es.md) y [`resilience`](/kustomize/components/resilience/README.es.md) | Los dos factores, pieza a pieza, y las políticas de Kyverno |
| 5 | [`argocd/`](/argocd/README.es.md) y sus [herramientas](/argocd/tools/README.es.md) | GitOps: cómo llega al clúster lo que hay en git, un [escenario](/argocd/README.es.md#un-escenario), [producción](/argocd/README.es.md#producción) y el autoescalador |
| 6 | [`observability/`](/observability/README.es.md) | Prometheus y Grafana: quién mide qué, y dónde se ve |
| 7 | [`k6/`](/k6/README.es.md) | La carga, el testigo y los tiempos de recuperación |
| 8 | [`chaos/`](/chaos/README.es.md) y [`isolation/`](/isolation/README.es.md) | Los fallos, el intruso y el vecino ruidoso |
| 9 | [`campaign/`](/campaign/README.es.md) y [`analysis/`](/analysis/README.es.md) | Todo junto, repetido y con estadística |
| 10 | [`ci/`](/ci/README.es.md) y sus [workflows](/.github/workflows/README.es.md) | El CI, el CD y la firma de las imágenes |
| 11 | [`terraform/`](/terraform/README.es.md) | Azure: el clúster como código, una sesión, y [**los límites de la cuenta y lo que decidieron**](/terraform/README.es.md#lo-que-azure-no-deja-y-lo-que-decidió) |
| 12 | [`entrance/`](/entrance/README.es.md) | La entrada pública, con TLS |

## Primeros pasos

### Desarrollo en local (Docker Compose)

[`compose.yaml`](/compose.yaml) levanta los 10 servicios (y `redis-cart`) con recarga automática, construidos con el `Dockerfile.dev` de cada uno:

```sh
docker compose up --build
```

La tienda queda en `http://localhost:8082`. `docker compose up <servicio>` arranca un solo servicio y los servicios de los que depende. El README de cada servicio (`src/<servicio>/README.es.md`) tiene las órdenes de los tests, la cobertura, el linter y el formato, que se ejecutan como etapas de su `Dockerfile.dev` (`docker build -f Dockerfile.dev --target <etapa> .`).

### Devcontainers

Cada servicio tiene un devcontainer en [`.devcontainer/<servicio>`](/.devcontainer/README.es.md) que reutiliza su servicio de `compose.yaml`; se abre desde VS Code con *Dev Containers: Reopen in Container*. Es la forma recomendada de trabajar en un servicio: lo arranca con recarga automática y da acceso al Docker del host, así que todas las órdenes de los README de los servicios se ejecutan desde dentro.

### Pruebas de punta a punta

[`e2e/`](/e2e/README.es.md) levanta la tienda con las imágenes de producción y la comprueba con [k6](https://k6.io) (`./e2e/run.sh`).

### Kubernetes

De cero a un escenario medido, desde la raíz del repositorio. La primera vez, antes, [lo que necesita el ordenador](/kind/README.es.md#lo-que-necesita).

**1. El clúster,** con Argo CD y las herramientas. Está listo cuando cada herramienta sale `Synced` y `Healthy`, en unos minutos. Las `boutique-*` salen `OutOfSync` y `Missing`: son los escenarios, y aún no se ha pedido ninguno.

```sh
./kind/up.sh
kubectl get applications -n argocd
```

**2. Un escenario,** el D, desde cero (menos de un minuto):

```sh
python3 argocd/scenario.py up boutique-d
kubectl get pods -n boutique-d -o wide      # todos 2/2: la app y su proxy
```

**3. Una ejecución corta** (~3 min): la carga, el testigo y un pod del catálogo que se mata al minuto de medir. Al acabar dice cuánto tardó en recuperarse, y deja los datos en `results/prueba/`. Mientras corre, se ve en [Grafana](#las-páginas-web).

```sh
FAULT=chaos/e2-pod-kill.yaml FAULT_AT=1m WARMUP=30s DURATION=2m k6/run.sh boutique-d prueba
```

**4. Quitarlo.** Las herramientas se quedan, listas para el siguiente:

```sh
python3 argocd/scenario.py down boutique-d
```

Lo mismo con `boutique-a` enseña la diferencia: sin una segunda réplica, al testigo le fallan compras hasta que el pod nuevo está listo.

**La tienda sola,** sin mesh ni ningún factor del experimento, sirve para probar Kubernetes a mano:

```sh
kubectl create namespace boutique
kubectl apply -k kustomize/base -n boutique
kubectl get pods -n boutique
kubectl delete namespace boutique           # la quita
```

En AKS es igual: los mismos escenarios y las mismas imágenes, del registro de GitHub. Lo que cambia es quién crea el clúster ([`terraform/`](/terraform/README.es.md#una-sesión)).

## Las páginas web

Nada del clúster se ve desde fuera. **`kubectl port-forward`** abre un puerto de este ordenador hacia un Service o un pod del clúster. Cada orden ocupa su terminal mientras se usa, y Ctrl+C la cierra.

| Página | Orden | Dirección | Qué se ve |
|---|---|---|---|
| **La tienda** de un escenario | `kubectl port-forward -n boutique-d svc/frontend 8082:80` | <http://localhost:8082> | Lo que ve un cliente. Con `docker compose`, la misma dirección, sin esta orden |
| **Grafana** | `kubectl port-forward -n monitoring svc/kube-prometheus-stack-grafana 3000:80` | <http://localhost:3000/dashboards> | [Los cuatro paneles](/observability/README.es.md#grafana) del experimento |
| **Prometheus** | `kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090:9090` | <http://localhost:9090/query> | [Cualquier métrica](/observability/README.es.md#prometheus), y en `/targets`, si puede leer a todos |
| **Argo CD** | `kubectl port-forward -n argocd svc/argocd-server 8080:80` | <http://localhost:8080> | [Qué hay desplegado](/argocd/README.es.md#la-página-web), con el árbol de cada aplicación |
| **El proxy de Istio** de un pod | `kubectl port-forward -n boutique-d deploy/frontend 15000:15000` | <http://localhost:15000> | [Lo que sabe ese proxy](/values/README.es.md#istio-el-mesh): sus destinos, y cuál ha expulsado |

Ninguna pide contraseña: solo puede abrirlas quien ya tiene acceso al clúster. Y las que están en internet:

| Página | Qué se ve |
|---|---|
| [GitHub Actions](https://github.com/pgr866/microservices-demo/actions) | [Cada workflow](/.github/workflows/README.es.md#verlos-y-lanzarlos) y sus logs |
| [Los paquetes](https://github.com/pgr866?tab=packages) | Las imágenes publicadas, con sus firmas |
| [Producción](https://boutique-tfm.spaincentral.cloudapp.azure.com) | La tienda en AKS, solo durante una sesión que la tenga |
| [El portal de Azure](https://portal.azure.com) | El clúster, y en *Cost Management*, lo gastado |

## Documentación

- [Registros de decisiones de arquitectura](/docs/adr/README.es.md), con las decisiones que hay detrás de la plataforma y del experimento.
- [Notas](/docs/notes/README.md) (en inglés), una por tema: qué es, cómo falla y cómo se mide.
- [Catálogo de fallos](/docs/fault-catalog.md) (en inglés), con todos los fallos provocados a propósito. «Fallo 20» es su número ahí.
