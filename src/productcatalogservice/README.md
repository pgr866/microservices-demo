# productcatalogservice

The Product Catalog service provides the list of products, product details, and search functionality for the online store.

## Build and run in production

```bash
docker build -t productcatalogservice:prod .
docker run --rm -p 3550:3550 -e PORT=3550 productcatalogservice:prod
```

## Development

The recommended way is the service's devcontainer (`.devcontainer/productcatalogservice`): in VS Code, run *Dev Containers: Reopen in Container* and select `productcatalogservice`. It starts the service with hot reload and gives you every tool used in this document.

The Docker commands of the following sections are stages of `Dockerfile.dev`; run every command from the service folder, `src/productcatalogservice`.

Without the devcontainer, start it with hot reload using Compose **from the repo root**:

```bash
docker compose up productcatalogservice
```

## Manual test request

Calls `ListProducts` and returns the product catalog as JSON:

```bash
docker exec productcatalogservice grpcurl -plaintext -import-path /protos -proto demo.proto \
  localhost:3550 hipstershop.ProductCatalogService/ListProducts
```

## Configuration

- `LOG_LEVEL`: `debug`, `info` (default), `warn` or `error`; per-request logs are `debug`, and `compose.yaml` sets `debug` for development.
- `PORT`: port to listen on (default `3550`).
- `EXTRA_LATENCY`: Go duration (e.g. `200ms`) added to every request, to simulate a slow service (default none).

## Testing and coverage

Runs the tests once and leaves in `reports/` what came out: the report of the tests (`test/`), the coverage (`coverage.txt`, in % of the statements, without `genproto/`) and the output (`test.log`). **Blocking**: it fails, here and in the CI, if a test fails, if there is none or if the coverage is under **50 %** (`MINIMUM_COVERAGE` in `Dockerfile.dev`).

```bash
docker build -f Dockerfile.dev --target test --output type=local,dest=. .
```

## Data races

Runs the tests with Go's race detector, which finds two goroutines that use the same memory at once. Only the code that the tests run is looked at. **Blocking**: the CI fails if it finds one.

```bash
docker build -f Dockerfile.dev --target race .
```

## Linting

Runs `golangci-lint`. **Non-blocking**: the CI shows what it finds as warnings next to the code, and never fails for it.

It reports **one intentional finding**, left on purpose to show that the linter works in CI: `S1002` (redundant comparison with a boolean) in the `PORT` check of `main()` (`server.go`). Do not fix it.

```bash
docker build -f Dockerfile.dev --target lint .
```

## Formatting

Formats the code in place with `gofmt`. **Non-blocking**: informative only, never fails the CI.

```bash
docker build -f Dockerfile.dev --target format --output type=local,dest=. .
docker build -f Dockerfile.dev --target format-check .
```

## Dependencies

Updates every module to its latest version and tidies `go.mod`/`go.sum`.

```bash
docker build -f Dockerfile.dev --target dependencies --output type=local,dest=. .
```

## Generated code

`genproto/` is generated from `protos/demo.proto` by `genproto.sh`. Regenerate it after changing the `.proto`:

```bash
docker build -f Dockerfile.dev --target codegen --build-context protos=../../protos --output type=local,dest=. .
```

## Vulnerability scan

Builds the production image and scans it with Trivy, for vulnerabilities and secrets and for misconfigurations in its build instructions, and the Go modules with `govulncheck`. The CI does it in every pull request and **only informs** ([`ci/`](../../ci/README.md#the-images)); the CD will run Trivy with `--severity CRITICAL --exit-code 10`, **blocking** the promotion of the image (with 1, the code of an error, not being able to look would be the same as finding something).

```bash
docker build -t productcatalogservice:prod .
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock aquasec/trivy:0.77.0 \
  image --scanners vuln,secret --image-config-scanners misconfig productcatalogservice:prod
```

```bash
docker build -f Dockerfile.dev --no-cache-filter vulncheck-run --target vulncheck .
```
