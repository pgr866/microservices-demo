# adservice

The Ad service provides advertisements based on context keys. If no context keys are provided, or none match a known category, it returns random ads.

## Build and run in production

```bash
docker build -t adservice:prod .
docker run --rm -p 9555:9555 -e PORT=9555 adservice:prod
```

## Development

The recommended way is the service's devcontainer (`.devcontainer/adservice`): in VS Code, run *Dev Containers: Reopen in Container* and select `adservice`. It starts the service with hot reload and gives you every tool used in this document.

The Docker commands of the following sections are stages of `Dockerfile.dev`; run every command from the service folder, `src/adservice`.

Without the devcontainer, start it with hot reload using Compose **from the repo root**:

```bash
docker compose up adservice
```

## Manual test request

Calls `GetAds` with a context key and returns the matching ads as JSON:

```bash
docker exec adservice grpcurl -plaintext -import-path /protos -proto demo.proto \
  -d '{"context_keys": ["kitchen"]}' \
  localhost:9555 hipstershop.AdService/GetAds
```

## Configuration

- `LOG_LEVEL`: `debug`, `info` (default), `warn` or `error`; per-request logs are `debug`, and `compose.yaml` sets `debug` for development.
- `PORT`: port to listen on (default `9555`).

## Testing and coverage

Runs the tests once and leaves in `reports/` what came out: the report of the tests (`test/`), the coverage (`coverage.txt`, in % of the instructions, the total of JaCoCo) and the output (`test.log`). **Blocking**: it fails, here and in the CI, if a test fails, if there is none or if the coverage is under **50 %** (`MINIMUM_COVERAGE` in `Dockerfile.dev`).

```bash
docker build -f Dockerfile.dev --target test --output type=local,dest=. .
```

## Linting

Runs Checkstyle. **Non-blocking**: the CI shows what it finds as warnings next to the code, and never fails for it.

It reports **one intentional finding**, left on purpose to show that the linter works in CI: `SimplifyBooleanExpression` (redundant comparison with `true`) in `blockUntilShutdown()` (`AdService.java`). Do not fix it.

```bash
docker build -f Dockerfile.dev --target lint .
```

## Formatting

Formats the code in place with google-java-format. **Non-blocking**: informative only, never fails the CI.

```bash
docker build -f Dockerfile.dev --target format --output type=local,dest=. .
docker build -f Dockerfile.dev --target format-check .
```

## Dependencies

Shows the resolved dependency tree and updates the Gradle wrapper; to update a dependency, change its version at the top of `build.gradle`.

```bash
docker build -f Dockerfile.dev --target dependencies --output type=local,dest=. .
```

## Generated code

`src/main/proto/demo.proto` is a copy of `protos/demo.proto` from which Gradle generates the Java code on every build. Refresh it with `genproto.sh` after changing the `.proto`:

```bash
docker build -f Dockerfile.dev --target codegen --build-context protos=../../protos --output type=local,dest=. .
```

## Vulnerability scan

Builds the production image and scans it with Trivy, for vulnerabilities and secrets and for misconfigurations in its build instructions. The CI does it in every pull request and **only informs** ([`ci/`](../../ci/README.md#the-images)); the CD will run it with `--severity CRITICAL --exit-code 10`, **blocking** the promotion of the image (with 1, the code of an error, not being able to look would be the same as finding something).

```bash
docker build -t adservice:prod .
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock aquasec/trivy:0.76.2 \
  image --scanners vuln,secret --image-config-scanners misconfig adservice:prod
```
