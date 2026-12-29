# cartservice

*[English](README.md)*

El servicio del carrito guarda en Redis los productos del carrito de cada usuario (o en memoria, si `REDIS_ADDR` no está definida) y lo ofrece por gRPC.

## Construir y ejecutar en producción

```bash
docker build -t cartservice:prod .
docker run --rm -p 7070:7070 -e ASPNETCORE_HTTP_PORTS=7070 cartservice:prod
```

## Desarrollo

Lo recomendado es el devcontainer del servicio (`.devcontainer/cartservice`): en VS Code, ejecuta *Dev Containers: Reopen in Container* y elige `cartservice`. Arranca el servicio con recarga automática y trae todas las herramientas que se usan en este documento.

Las órdenes de Docker de los apartados siguientes son etapas de `Dockerfile.dev`; todas se ejecutan desde la carpeta del servicio, `src/cartservice`.

Sin el devcontainer, se arranca con recarga automática con Compose **desde la raíz del repositorio**:

```bash
docker compose up cartservice
```

También arranca `redis-cart`, el mismo Redis que usa en el clúster.

## Petición de prueba a mano

Llama a `AddItem` para meter un producto en el carrito de un usuario, y después a `GetCart`, que devuelve ese carrito en JSON:

```bash
docker exec cartservice grpcurl -plaintext -import-path /protos -proto demo.proto \
  -d '{"user_id": "user-1", "item": {"product_id": "OLJCESPC7Z", "quantity": 2}}' \
  localhost:7070 hipstershop.CartService/AddItem

docker exec cartservice grpcurl -plaintext -import-path /protos -proto demo.proto \
  -d '{"user_id": "user-1"}' \
  localhost:7070 hipstershop.CartService/GetCart
```

## Configuración

- `LOG_LEVEL`: `debug`, `info` (por defecto), `warn` o `error`; los logs de cada petición son de nivel `debug`, y `compose.yaml` pone `debug` para el desarrollo.
- `ASPNETCORE_HTTP_PORTS`: puerto en el que escucha (por defecto, `8080`, el de ASP.NET Core).
- `REDIS_ADDR`: `host:puerto` de Redis; sin ella, los carritos se guardan en memoria y se pierden al reiniciar.

## Tests y cobertura

Ejecuta los tests una vez y deja en `reports/` lo que salió: el informe de los tests (`test/`), la cobertura (`coverage.txt`, en % de las líneas, el total de Coverlet) y la salida (`test.log`). **Bloquea**: falla, aquí y en el CI, si falla un test, si no hay ninguno o si la cobertura baja del **70 %** (`MINIMUM_COVERAGE` en `Dockerfile.dev`).

```bash
docker build -f Dockerfile.dev --target test --output type=local,dest=. .
```

## Linter

Ejecuta `dotnet format --verify-no-changes`. **No bloquea**: el CI enseña lo que encuentra en el log de su paso, y nunca falla por ello.

Da **un único hallazgo, a propósito**, para demostrar que el linter funciona en el CI: `WHITESPACE` (espacios de más antes de `;`) en la llamada a `RequireUserId(...)` de `EmptyCart` (`src/services/CartService.cs`). No hay que corregirlo.

```bash
docker build -f Dockerfile.dev --target lint .
```

## Formato

Da formato al código, en los propios archivos, con `dotnet format`, la misma herramienta que el linter ejecuta con `--verify-no-changes`.

Como es la misma herramienta, también corrige el hallazgo del linter que está a propósito: descarta ese cambio con `git checkout -- src/services/CartService.cs`.

```bash
docker build -f Dockerfile.dev --target format --output type=local,dest=. .
```

## Dependencias

Enumera los paquetes de NuGet atrasados, vulnerables u obsoletos; para actualizar uno, cambia su versión en el `.csproj`.

```bash
docker build -f Dockerfile.dev --target dependencies .
```

## Código generado

`src/protos/Cart.proto` es la parte del carrito de `protos/demo.proto`, de la que `Grpc.Tools` genera el código C# en cada compilación. Después de cambiar el `.proto`, copia ahí el cambio a mano.

## Análisis de vulnerabilidades

Construye la imagen de producción y la analiza con Trivy, en busca de vulnerabilidades, de secretos y de malas configuraciones en sus instrucciones de construcción. El CI lo hace en cada pull request y **solo informa** ([`ci/`](../../ci/README.es.md#las-imágenes)); el CD no firma ninguna imagen si una tiene una vulnerabilidad crítica o un secreto. El programa es un solo archivo con sus librerías dentro, que Trivy no puede ver, así que la imagen lleva también la lista de ellas (`/usr/share/cartservice`).

```bash
docker build -t cartservice:prod .
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock aquasec/trivy:0.77.0 \
  image --scanners vuln,secret --image-config-scanners misconfig cartservice:prod
```
