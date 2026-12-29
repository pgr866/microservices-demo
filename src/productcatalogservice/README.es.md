# productcatalogservice

*[English](README.md)*

El servicio del catálogo da la lista de productos, el detalle de cada uno y la búsqueda de la tienda.

## Construir y ejecutar en producción

```bash
docker build -t productcatalogservice:prod .
docker run --rm -p 3550:3550 -e PORT=3550 productcatalogservice:prod
```

## Desarrollo

Lo recomendado es el devcontainer del servicio (`.devcontainer/productcatalogservice`): en VS Code, ejecuta *Dev Containers: Reopen in Container* y elige `productcatalogservice`. Arranca el servicio con recarga automática y trae todas las herramientas que se usan en este documento.

Las órdenes de Docker de los apartados siguientes son etapas de `Dockerfile.dev`; todas se ejecutan desde la carpeta del servicio, `src/productcatalogservice`.

Sin el devcontainer, se arranca con recarga automática con Compose **desde la raíz del repositorio**:

```bash
docker compose up productcatalogservice
```

## Petición de prueba a mano

Llama a `ListProducts` y devuelve el catálogo de productos en JSON:

```bash
docker exec productcatalogservice grpcurl -plaintext -import-path /protos -proto demo.proto \
  localhost:3550 hipstershop.ProductCatalogService/ListProducts
```

## Configuración

- `LOG_LEVEL`: `debug`, `info` (por defecto), `warn` o `error`; los logs de cada petición son de nivel `debug`, y `compose.yaml` pone `debug` para el desarrollo.
- `PORT`: puerto en el que escucha (por defecto, `3550`).
- `EXTRA_LATENCY`: duración, en el formato de Go (por ejemplo, `200ms`), que se añade a cada petición para simular un servicio lento (por defecto, ninguna).

## Tests y cobertura

Ejecuta los tests una vez y deja en `reports/` lo que salió: el informe de los tests (`test/`), la cobertura (`coverage.txt`, en % de las sentencias, sin `genproto/`) y la salida (`test.log`). **Bloquea**: falla, aquí y en el CI, si falla un test, si no hay ninguno o si la cobertura baja del **50 %** (`MINIMUM_COVERAGE` en `Dockerfile.dev`).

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

Da **un único hallazgo, a propósito**, para demostrar que el linter funciona en el CI: `S1002` (una comparación con un booleano que sobra) en la comprobación de `PORT` de `main()` (`server.go`). No hay que corregirlo.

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
docker build -t productcatalogservice:prod .
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock aquasec/trivy:0.77.0 \
  image --scanners vuln,secret --image-config-scanners misconfig productcatalogservice:prod
```

```bash
docker build -f Dockerfile.dev --no-cache-filter vulncheck-run --target vulncheck .
```
