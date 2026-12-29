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

| Portada | Página de la compra |
| --- | --- |
| [![Captura de la portada de la tienda](/docs/img/online-boutique-frontend-1.png)](/docs/img/online-boutique-frontend-1.png) | [![Captura de la página de la compra](/docs/img/online-boutique-frontend-2.png)](/docs/img/online-boutique-frontend-2.png) |

## Primeros pasos

### Desarrollo en local (Docker Compose)

[`compose.yaml`](/compose.yaml) levanta los 10 servicios (y `redis-cart`) con recarga automática, construidos con el `Dockerfile.dev` de cada uno:

```sh
docker compose up --build
```

La tienda queda en `http://localhost:8082`. `docker compose up <servicio>` arranca un solo servicio y los servicios de los que depende. El README de cada servicio (`src/<servicio>/README.es.md`) tiene las órdenes de los tests, la cobertura, el linter y el formato, que se ejecutan como etapas de su `Dockerfile.dev` (`docker build -f Dockerfile.dev --target <etapa> .`).

### Devcontainers

Cada servicio tiene un devcontainer en [`.devcontainer/<servicio>`](/.devcontainer/README.es.md) que reutiliza su servicio de `compose.yaml`; se abre desde VS Code con *Dev Containers: Reopen in Container*. Es la forma recomendada de trabajar en un servicio: lo arranca con recarga automática y da acceso al Docker del host, así que todas las órdenes de los README de los servicios se ejecutan desde dentro. El grupo dueño del socket de Docker (`DOCKER_GID`) se busca en cada arranque: el `initializeCommand` del devcontainer lo escribe en `.env`. Lo único que hay que poner en el host es `BUILDX_BAKE_ENTITLEMENTS_FS=0`, en el entorno desde el que arranca VS Code (por ejemplo, en `~/.profile`): Compose construye con Bake, que si no, se niega a leer el Dockerfile que la extensión Dev Containers genera fuera del contexto de construcción.

### Pruebas de punta a punta

[`e2e/`](/e2e/README.es.md) levanta la tienda con las imágenes de producción y la comprueba con [k6](https://k6.io) (`./e2e/run.sh`).

### Kubernetes

[`kind/`](/kind/README.es.md) crea un clúster local de varios nodos, montado como el de AKS, con Argo CD y las herramientas (`./kind/up.sh`). Para probar ahí la tienda, con las imágenes del registro de GitHub y sin ningún factor del experimento:

```sh
kubectl create namespace boutique
kubectl apply -k kustomize/base -n boutique
kubectl get pods -n boutique
```

[`kustomize/`](/kustomize/README.es.md) construye los cuatro escenarios del experimento a partir de esa base común, cada uno en su namespace, y Argo CD los despliega ([`argocd/`](/argocd/README.es.md#un-escenario)). En AKS, cuya infraestructura está en [`terraform/`](/terraform/README.es.md), las imágenes vienen del registro de GitHub, como en kind.

[`k6/`](/k6/README.es.md) carga un escenario como lo hace el experimento, desde dentro del clúster: la carga a tasa constante, un usuario que vigila y la calibración de la tasa (`k6/run.sh boutique-a a-1`). [`chaos/`](/chaos/README.es.md) tiene los fallos que se provocan mientras tanto, con Chaos Mesh: un pod que se mata, y una réplica que deja de contestar mientras Kubernetes la ve sana. [`isolation/`](/isolation/README.es.md) tiene un intruso que intenta leer los carritos y un vecino ruidoso que se queda con la CPU de su nodo. [`campaign/`](/campaign/README.es.md) lo ejecuta todo, en cada escenario y varias veces, con una sola orden, y dice qué falta. [`observability/`](/observability/README.es.md) es lo que Prometheus y Grafana leen y enseñan. [`argocd/`](/argocd/README.es.md) es lo que Argo CD despliega desde este repositorio: las herramientas, con los ajustes de [`values/`](/values/README.es.md); cada escenario, cuando una ejecución lo pide; y [producción](/argocd/README.es.md#producción), fuera del experimento, con todas las medidas en uso a la vez y su [entrada pública](/entrance/README.es.md).

## Documentación

- [Desarrollo](/docs/development-guide.md), para aprender a ejecutar y desarrollar esta aplicación en local.
- [Registros de decisiones de arquitectura](/docs/adr/README.es.md), con las decisiones que hay detrás de la plataforma y del experimento.
