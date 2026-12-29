# paymentservice

*[English](README.md)*

El servicio de pago cobra la cantidad indicada en la tarjeta de crédito indicada (de mentira) y devuelve un identificador de la transacción.

## Construir y ejecutar en producción

```bash
docker build -t paymentservice:prod .
docker run --rm -p 50052:50052 -e PORT=50052 paymentservice:prod
```

## Desarrollo

Lo recomendado es el devcontainer del servicio (`.devcontainer/paymentservice`): en VS Code, ejecuta *Dev Containers: Reopen in Container* y elige `paymentservice`. Arranca el servicio con recarga automática y trae todas las herramientas que se usan en este documento.

Después de cambiar `package.json`, ejecuta antes `docker compose down -v paymentservice`, para que el volumen de `node_modules` se vuelva a llenar.

Las órdenes de Docker de los apartados siguientes son etapas de `Dockerfile.dev`; todas se ejecutan desde la carpeta del servicio, `src/paymentservice`.

Sin el devcontainer, se arranca con recarga automática con Compose **desde la raíz del repositorio**:

```bash
docker compose up paymentservice
```

## Petición de prueba a mano

Llama a `Charge` y devuelve en JSON un identificador de transacción de mentira:

```bash
docker exec paymentservice grpcurl -plaintext -import-path /protos -proto demo.proto \
  -d '{"amount": {"currency_code": "USD", "units": 10, "nanos": 0}, "credit_card": {"credit_card_number": "4432-8015-6152-0454", "credit_card_cvv": 672, "credit_card_expiration_year": 2030, "credit_card_expiration_month": 1}}' \
  localhost:50052 hipstershop.PaymentService/Charge
```

## Configuración

- `LOG_LEVEL`: `debug`, `info` (por defecto), `warn` o `error`; los logs de cada petición son de nivel `debug`, y `compose.yaml` pone `debug` para el desarrollo.
- `PORT`: puerto en el que escucha (por defecto, `50052`).

## Tests y cobertura

Ejecuta los tests una vez y deja en `reports/` lo que salió: el informe de los tests (`test/`), la cobertura (`coverage.txt`, en % de las sentencias, la primera columna de Jest) y la salida (`test.log`). **Bloquea**: falla, aquí y en el CI, si falla un test, si no hay ninguno o si la cobertura baja del **70 %** (`MINIMUM_COVERAGE` en `Dockerfile.dev`).

```bash
docker build -f Dockerfile.dev --target test --output type=local,dest=. .
```

## Linter

Ejecuta ESLint. **No bloquea**: el CI enseña lo que encuentra en el log de su paso, y nunca falla por ello.

Da **un único hallazgo, a propósito**, para demostrar que el linter funciona en el CI: `no-extra-boolean-cast` (un `!!` que sobra) en la comprobación de la caducidad de la tarjeta de `charge.js`. No hay que corregirlo.

```bash
docker build -f Dockerfile.dev --target lint .
```

## Formato

Da formato al código, en los propios archivos, con Prettier (`.prettierrc.json`). **No bloquea**: solo informa, y nunca hace fallar el CI.

```bash
docker build -f Dockerfile.dev --target format --output type=local,dest=. .
docker build -f Dockerfile.dev --target format-check .
```

## Dependencias

Enumera las dependencias atrasadas y las vulnerabilidades conocidas, y renueva `package-lock.json`; para actualizar una, cambia antes su versión en `package.json`.

```bash
docker build -f Dockerfile.dev --target dependencies --output type=local,dest=. .
```

## Código generado

`proto/` es una copia de `protos/` que `@grpc/proto-loader` lee en ejecución. Se renueva con `genproto.sh` después de cambiar el `.proto`:

```bash
docker build -f Dockerfile.dev --target codegen --build-context protos=../../protos --output type=local,dest=. .
```

## Análisis de vulnerabilidades

Construye la imagen de producción y la analiza con Trivy, en busca de vulnerabilidades, de secretos y de malas configuraciones en sus instrucciones de construcción. El CI lo hace en cada pull request y **solo informa** ([`ci/`](../../ci/README.es.md#las-imágenes)); el CD no firma ninguna imagen si una tiene una vulnerabilidad crítica o un secreto.

```bash
docker build -t paymentservice:prod .
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock aquasec/trivy:0.77.0 \
  image --scanners vuln,secret --image-config-scanners misconfig paymentservice:prod
```
