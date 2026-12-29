# emailservice

*[English](README.md)*

El servicio de correo apunta en su log la petición de enviar el correo que confirma un pedido. Hoy siempre funciona en modo simulado (no se envía ningún correo de verdad).

## Construir y ejecutar en producción

```bash
docker build -t emailservice:prod .
docker run --rm -p 8080:8080 -e PORT=8080 emailservice:prod
```

## Desarrollo

Lo recomendado es el devcontainer del servicio (`.devcontainer/emailservice`): en VS Code, ejecuta *Dev Containers: Reopen in Container* y elige `emailservice`. Arranca el servicio con recarga automática y trae todas las herramientas que se usan en este documento.

Las órdenes de Docker de los apartados siguientes son etapas de `Dockerfile.dev`; todas se ejecutan desde la carpeta del servicio, `src/emailservice`.

Sin el devcontainer, se arranca con recarga automática con Compose **desde la raíz del repositorio**:

```bash
docker compose up emailservice
```

## Petición de prueba a mano

Llama a `SendOrderConfirmation` y devuelve una respuesta vacía en JSON:

```bash
docker exec emailservice grpcurl -plaintext -import-path /protos -proto demo.proto \
  -d '{"email": "someone@example.com", "order": {"order_id": "123", "shipping_tracking_id": "TRACK-1"}}' \
  localhost:8080 hipstershop.EmailService/SendOrderConfirmation
```

## Configuración

- `LOG_LEVEL`: `debug`, `info` (por defecto), `warn` o `error`; los logs de cada petición son de nivel `debug`, y `compose.yaml` pone `debug` para el desarrollo.
- `PORT`: puerto en el que escucha (por defecto, `8080`).
- `MAX_WORKERS`: hilos que atienden llamadas a la vez (por defecto, `50`; tiene que ser un entero positivo, o el servicio termina al arrancar con una línea de log en JSON). Se admiten hasta el doble de llamadas; cualquier otra recibe `RESOURCE_EXHAUSTED` al momento, en vez de esperar en una cola sin límite hasta que se le acabe el plazo.

## Tests y cobertura

Ejecuta los tests una vez y deja en `reports/` lo que salió: el informe de los tests (`test/`), la cobertura (`coverage.txt`, en % de las líneas y las ramas, el total de coverage.py) y la salida (`test.log`). **Bloquea**: falla, aquí y en el CI, si falla un test, si no hay ninguno o si la cobertura baja del **70 %** (`MINIMUM_COVERAGE` en `Dockerfile.dev`).

```bash
docker build -f Dockerfile.dev --target test --output type=local,dest=. .
```

## Linter

Ejecuta `ruff check`. **No bloquea**: el CI enseña lo que encuentra en el log de su paso, y nunca falla por ello.

Da **un único hallazgo, a propósito**, para demostrar que el linter funciona en el CI: `SIM210` (un `True if ... else False` que sobra) en `add_fields()` (`logger.py`). No hay que corregirlo.

```bash
docker build -f Dockerfile.dev --target lint .
```

## Formato

Da formato al código, en los propios archivos, con `ruff format`. **No bloquea**: solo informa, y nunca hace fallar el CI.

```bash
docker build -f Dockerfile.dev --target format --output type=local,dest=. .
docker build -f Dockerfile.dev --target format-check .
```

## Dependencias

Vuelve a generar `requirements.txt` a partir de `requirements.in`, con las últimas versiones y el hash de cada archivo de cada paquete, que se comprueba al construir las imágenes (`--require-hashes`); las dependencias directas se fijan a mano en los archivos `.in`.

```bash
docker build -f Dockerfile.dev --target dependencies --output type=local,dest=. .
```

## Código generado

`genproto.sh` genera `demo_pb2.py` y `demo_pb2_grpc.py` a partir de `protos/demo.proto`. Se vuelven a generar después de cambiar el `.proto`:

```bash
docker build -f Dockerfile.dev --target codegen --build-context protos=../../protos --output type=local,dest=. .
```

## Análisis de vulnerabilidades

Construye la imagen de producción y la analiza con Trivy, en busca de vulnerabilidades, de secretos y de malas configuraciones en sus instrucciones de construcción. El CI lo hace en cada pull request y **solo informa** ([`ci/`](../../ci/README.es.md#las-imágenes)); el CD no firma ninguna imagen si una tiene una vulnerabilidad crítica o un secreto.

```bash
docker build -t emailservice:prod .
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock aquasec/trivy:0.77.0 \
  image --scanners vuln,secret --image-config-scanners misconfig emailservice:prod
```
