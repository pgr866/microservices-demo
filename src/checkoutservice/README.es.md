# checkoutservice

*[English](README.md)*

El servicio de compra recoge el carrito del usuario, prepara el pedido y coordina el pago, el envío y el correo de aviso.

## Construir y ejecutar en producción

Necesita llegar a sus seis dependencias en sus puertos de `localhost` (por ejemplo, con `docker compose up -d --wait shippingservice productcatalogservice cartservice currencyservice emailservice paymentservice` desde la raíz del repositorio).

```bash
docker build -t checkoutservice:prod .
docker run --rm --network host -e PORT=5050 \
  -e SHIPPING_SERVICE_ADDR=localhost:50051 -e PRODUCT_CATALOG_SERVICE_ADDR=localhost:3550 \
  -e CART_SERVICE_ADDR=localhost:7070 -e CURRENCY_SERVICE_ADDR=localhost:7000 \
  -e EMAIL_SERVICE_ADDR=localhost:8080 -e PAYMENT_SERVICE_ADDR=localhost:50052 \
  checkoutservice:prod
```

## Desarrollo

Lo recomendado es el devcontainer del servicio (`.devcontainer/checkoutservice`): en VS Code, ejecuta *Dev Containers: Reopen in Container* y elige `checkoutservice`. Arranca el servicio con recarga automática y trae todas las herramientas que se usan en este documento.

Las órdenes de Docker de los apartados siguientes son etapas de `Dockerfile.dev`; todas se ejecutan desde la carpeta del servicio, `src/checkoutservice`.

Sin el devcontainer, se arranca con recarga automática con Compose **desde la raíz del repositorio**:

```bash
docker compose up checkoutservice
```

También arranca `shippingservice`, `productcatalogservice`, `cartservice` (y `redis-cart`), `currencyservice`, `emailservice` y `paymentservice`, de los que depende.

## Petición de prueba a mano

Mete un producto en el carrito de `user-1` (`cartservice`), y después llama a `PlaceOrder` y devuelve en JSON el pedido hecho:

```bash
docker exec checkoutservice grpcurl -plaintext -import-path /protos -proto demo.proto \
  -d '{"user_id": "user-1", "item": {"product_id": "OLJCESPC7Z", "quantity": 2}}' \
  cartservice:7070 hipstershop.CartService/AddItem

docker exec checkoutservice grpcurl -plaintext -import-path /protos -proto demo.proto \
  -d '{"user_id": "user-1", "user_currency": "EUR", "email": "someone@example.com", "address": {"street_address": "1600 Amphitheatre Parkway", "city": "Mountain View", "state": "CA", "country": "USA", "zip_code": 94043}, "credit_card": {"credit_card_number": "4432801561520454", "credit_card_cvv": 672, "credit_card_expiration_year": 2030, "credit_card_expiration_month": 1}}' \
  localhost:5050 hipstershop.CheckoutService/PlaceOrder
```

## Configuración

- `LOG_LEVEL`: `debug`, `info` (por defecto), `warn` o `error`; los logs de cada petición son de nivel `debug`, y `compose.yaml` pone `debug` para el desarrollo.
- `PORT`: puerto en el que escucha (por defecto, `5050`).
- `CART_SERVICE_ADDR`, `CURRENCY_SERVICE_ADDR`, `EMAIL_SERVICE_ADDR`, `PAYMENT_SERVICE_ADDR`, `PRODUCT_CATALOG_SERVICE_ADDR`, `SHIPPING_SERVICE_ADDR`: `host:puerto` de cada servicio al que llama (obligatorias).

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
docker build -t checkoutservice:prod .
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock aquasec/trivy:0.77.0 \
  image --scanners vuln,secret --image-config-scanners misconfig checkoutservice:prod
```

```bash
docker build -f Dockerfile.dev --no-cache-filter vulncheck-run --target vulncheck .
```
