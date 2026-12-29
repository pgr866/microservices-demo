# adservice

*[English](README.md)*

El servicio de anuncios devuelve anuncios según unas palabras de contexto. Si no se le da ninguna, o ninguna coincide con una categoría conocida, devuelve anuncios al azar.

## Construir y ejecutar en producción

```bash
docker build -t adservice:prod .
docker run --rm -p 9555:9555 -e PORT=9555 adservice:prod
```

## Desarrollo

Lo recomendado es el devcontainer del servicio (`.devcontainer/adservice`): en VS Code, ejecuta *Dev Containers: Reopen in Container* y elige `adservice`. Arranca el servicio con recarga automática y trae todas las herramientas que se usan en este documento.

Las órdenes de Docker de los apartados siguientes son etapas de `Dockerfile.dev`; todas se ejecutan desde la carpeta del servicio, `src/adservice`.

Sin el devcontainer, se arranca con recarga automática con Compose **desde la raíz del repositorio**:

```bash
docker compose up adservice
```

## Petición de prueba a mano

Llama a `GetAds` con una palabra de contexto y devuelve en JSON los anuncios que coinciden:

```bash
docker exec adservice grpcurl -plaintext -import-path /protos -proto demo.proto \
  -d '{"context_keys": ["kitchen"]}' \
  localhost:9555 hipstershop.AdService/GetAds
```

## Configuración

- `LOG_LEVEL`: `debug`, `info` (por defecto), `warn` o `error`; los logs de cada petición son de nivel `debug`, y `compose.yaml` pone `debug` para el desarrollo.
- `PORT`: puerto en el que escucha (por defecto, `9555`).

## Tests y cobertura

Ejecuta los tests una vez y deja en `reports/` lo que salió: el informe de los tests (`test/`), la cobertura (`coverage.txt`, en % de las instrucciones, el total de JaCoCo) y la salida (`test.log`). **Bloquea**: falla, aquí y en el CI, si falla un test, si no hay ninguno o si la cobertura baja del **50 %** (`MINIMUM_COVERAGE` en `Dockerfile.dev`).

```bash
docker build -f Dockerfile.dev --target test --output type=local,dest=. .
```

## Linter

Ejecuta Checkstyle. **No bloquea**: el CI enseña lo que encuentra en el log de su paso, y nunca falla por ello.

Da **un único hallazgo, a propósito**, para demostrar que el linter funciona en el CI: `SimplifyBooleanExpression` (una comparación con `true` que sobra) en `blockUntilShutdown()` (`AdService.java`). No hay que corregirlo.

```bash
docker build -f Dockerfile.dev --target lint .
```

## Formato

Da formato al código, en los propios archivos, con google-java-format. **No bloquea**: solo informa, y nunca hace fallar el CI.

```bash
docker build -f Dockerfile.dev --target format --output type=local,dest=. .
docker build -f Dockerfile.dev --target format-check .
```

## Dependencias

Enseña el árbol de dependencias resuelto y actualiza el wrapper de Gradle; para actualizar una dependencia, cambia su versión al principio de `build.gradle`.

```bash
docker build -f Dockerfile.dev --target dependencies --output type=local,dest=. .
```

## Código generado

`src/main/proto/demo.proto` es una copia de `protos/demo.proto`, de la que Gradle genera el código Java en cada compilación. Se renueva con `genproto.sh` después de cambiar el `.proto`:

```bash
docker build -f Dockerfile.dev --target codegen --build-context protos=../../protos --output type=local,dest=. .
```

## Análisis de vulnerabilidades

Construye la imagen de producción y la analiza con Trivy, en busca de vulnerabilidades, de secretos y de malas configuraciones en sus instrucciones de construcción. El CI lo hace en cada pull request y **solo informa** ([`ci/`](../../ci/README.es.md#las-imágenes)); el CD no firma ninguna imagen si una tiene una vulnerabilidad crítica o un secreto.

```bash
docker build -t adservice:prod .
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock aquasec/trivy:0.77.0 \
  image --scanners vuln,secret --image-config-scanners misconfig adservice:prod
```
