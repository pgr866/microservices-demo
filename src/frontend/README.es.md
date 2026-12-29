# frontend

*[English](README.md)*

El servicio `frontend` es la tienda web: un servidor HTTP que genera las páginas (catálogo, producto, carrito, compra) y llama a los demás servicios por gRPC.

## Construir y ejecutar en producción

Necesita llegar a sus siete dependencias en sus puertos de `localhost` (por ejemplo, con `docker compose up -d --wait productcatalogservice currencyservice cartservice recommendationservice shippingservice checkoutservice adservice` desde la raíz del repositorio).

```bash
docker build -t frontend:prod .
docker run --rm --network host -e PORT=8082 \
  -e PRODUCT_CATALOG_SERVICE_ADDR=localhost:3550 -e CURRENCY_SERVICE_ADDR=localhost:7000 \
  -e CART_SERVICE_ADDR=localhost:7070 -e RECOMMENDATION_SERVICE_ADDR=localhost:8081 \
  -e SHIPPING_SERVICE_ADDR=localhost:50051 -e CHECKOUT_SERVICE_ADDR=localhost:5050 \
  -e AD_SERVICE_ADDR=localhost:9555 \
  frontend:prod
```

## Desarrollo

Lo recomendado es el devcontainer del servicio (`.devcontainer/frontend`): en VS Code, ejecuta *Dev Containers: Reopen in Container* y elige `frontend`. Arranca el servicio con recarga automática y trae todas las herramientas que se usan en este documento.

Las órdenes de Docker de los apartados siguientes son etapas de `Dockerfile.dev`; todas se ejecutan desde la carpeta del servicio, `src/frontend`.

Sin el devcontainer, se arranca con recarga automática con Compose **desde la raíz del repositorio**:

```bash
docker compose up frontend
```

También arranca `productcatalogservice`, `currencyservice`, `cartservice` (y `redis-cart`), `recommendationservice`, `shippingservice`, `checkoutservice` (y sus dependencias) y `adservice`, de los que depende.

## Petición de prueba a mano

Llama a la comprobación de salud y a la portada:

```bash
docker exec frontend curl -s http://localhost:8082/_healthz
docker exec frontend curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8082/
```

## Configuración

- `LOG_LEVEL`: `debug`, `info` (por defecto), `warn` o `error`; los logs de cada petición son de nivel `debug`, y `compose.yaml` pone `debug` para el desarrollo.
- `PORT`: puerto en el que escucha (por defecto, `8082`).
- `LISTEN_ADDR`: dirección en la que escucha (por defecto, vacía: todas las interfaces).
- `REQUEST_TIMEOUT`: duración, en el formato de Go, tras la que se corta cada petición; el plazo baja por toda la cadena de llamadas (por defecto, `5s`).
- `BASE_URL`: prefijo de la ruta en las redirecciones, cuando la tienda se sirve bajo una subruta (por defecto, vacío).
- `ENV_PLATFORM`: `local` (por defecto), `gcp`, `azure`, `aws`, `onprem` o `alibaba`; solo cambia el cartel.
- `FRONTEND_MESSAGE`: texto opcional del cartel.
- `CYMBAL_BRANDING`: `true` para la otra imagen de marca (por defecto, `false`).
- `ENABLE_SINGLE_SHARED_SESSION`: con `true`, todos los visitantes comparten una sola sesión (por defecto, `false`).
- `AD_SERVICE_ADDR`, `CART_SERVICE_ADDR`, `CHECKOUT_SERVICE_ADDR`, `CURRENCY_SERVICE_ADDR`, `PRODUCT_CATALOG_SERVICE_ADDR`, `RECOMMENDATION_SERVICE_ADDR`, `SHIPPING_SERVICE_ADDR`: `host:puerto` de cada servicio al que llama (obligatorias).

## Detrás de TLS

La tienda sirve HTTP sin cifrar: el TLS termina en la entrada pública del clúster, que reenvía cada petición con `X-Forwarded-Proto: https`, escrito encima de lo que mandara el cliente. Solo entonces las cookies son `Secure` y las respuestas llevan HSTS (`Strict-Transport-Security`, un año, solo este host). Dentro del clúster, el proxy de quien llama dice `http`, así que la carga del experimento, que llama a `frontend` por HTTP sin cifrar, recibe cookies que sí devuelve. Un cliente que mande `X-Forwarded-Proto: https` a mano solo consigue cookies que su propio HTTP sin cifrar no devolverá.

## Tests y cobertura

Ejecuta los tests una vez y deja en `reports/` lo que salió: el informe de los tests (`test/`), la cobertura (`coverage.txt`, en % de las sentencias, sin `genproto/`) y la salida (`test.log`). **Bloquea**: falla, aquí y en el CI, si falla un test, si no hay ninguno o si la cobertura baja del **70 %** (`MINIMUM_COVERAGE` en `Dockerfile.dev`).

```bash
docker build -f Dockerfile.dev --target test --output type=local,dest=. .
```

## Carreras de datos

Ejecuta los tests con el detector de carreras de Go, que encuentra dos goroutines que usan la misma memoria a la vez. Solo mira el código que ejecutan los tests. **Bloquea**: el CI falla si encuentra una.

```bash
docker build -f Dockerfile.dev --target race .
```

## Linter

Ejecuta `golangci-lint`. **No bloquea**: el CI enseña lo que encuentra en el log de su paso, y nunca falla por ello.

Da **un único hallazgo, a propósito**, para demostrar que el linter funciona en el CI: `S1002` (una comparación con un booleano que sobra) en la comprobación de `PORT` de `main()` (`main.go`). No hay que corregirlo.

```bash
docker build -f Dockerfile.dev --target lint .
```

## Formato

Da formato al código, en los propios archivos, con `gofmt`. **No bloquea**: solo informa, y nunca hace fallar el CI.

```bash
docker build -f Dockerfile.dev --target format --output type=local,dest=. .
docker build -f Dockerfile.dev --target format-check .
```

## Dependencias

Actualiza todos los módulos a su última versión y ordena `go.mod` y `go.sum`.

```bash
docker build -f Dockerfile.dev --target dependencies --output type=local,dest=. .
```

## Código generado

`genproto.sh` genera `genproto/` a partir de `protos/demo.proto`. Se vuelve a generar después de cambiar el `.proto`:

```bash
docker build -f Dockerfile.dev --target codegen --build-context protos=../../protos --output type=local,dest=. .
```

## Análisis de vulnerabilidades

Construye la imagen de producción y la analiza con Trivy, en busca de vulnerabilidades, de secretos y de malas configuraciones en sus instrucciones de construcción, y los módulos de Go con `govulncheck`. El CI lo hace en cada pull request y **solo informa** ([`ci/`](../../ci/README.es.md#las-imágenes)); el CD no firma ninguna imagen si una tiene una vulnerabilidad crítica o un secreto.

```bash
docker build -t frontend:prod .
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock aquasec/trivy:0.77.0 \
  image --scanners vuln,secret --image-config-scanners misconfig frontend:prod
```

```bash
docker build -f Dockerfile.dev --no-cache-filter vulncheck-run --target vulncheck .
```
