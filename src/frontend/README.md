# frontend

The Frontend service is the web shop: an HTTP server that renders the pages (catalog, product, cart, checkout) and calls the other services over gRPC.

## Build and run in production

Needs its seven dependencies reachable on their `localhost` ports (e.g. `docker compose up -d --wait productcatalogservice currencyservice cartservice recommendationservice shippingservice checkoutservice adservice` from the repo root).

```bash
docker build -t frontend:prod .
docker run --rm --network host -e PORT=8082 \
  -e PRODUCT_CATALOG_SERVICE_ADDR=localhost:3550 -e CURRENCY_SERVICE_ADDR=localhost:7000 \
  -e CART_SERVICE_ADDR=localhost:7070 -e RECOMMENDATION_SERVICE_ADDR=localhost:8081 \
  -e SHIPPING_SERVICE_ADDR=localhost:50051 -e CHECKOUT_SERVICE_ADDR=localhost:5050 \
  -e AD_SERVICE_ADDR=localhost:9555 \
  frontend:prod
```

## Development

The recommended way is the service's devcontainer (`.devcontainer/frontend`): in VS Code, run *Dev Containers: Reopen in Container* and select `frontend`. It starts the service with hot reload and gives you every tool used in this document.

The Docker commands of the following sections are stages of `Dockerfile.dev`; run every command from the service folder, `src/frontend`.

Without the devcontainer, start it with hot reload using Compose **from the repo root**:

```bash
docker compose up frontend
```

Also starts `productcatalogservice`, `currencyservice`, `cartservice` (and `redis-cart`), `recommendationservice`, `shippingservice`, `checkoutservice` (and its dependencies) and `adservice`, which it depends on.

## Manual test request

Calls the health endpoint and the home page:

```bash
docker exec frontend curl -s http://localhost:8082/_healthz
docker exec frontend curl -s -o /dev/null -w "%{http_code}\n" http://localhost:8082/
```

## Configuration

- `LOG_LEVEL`: `debug`, `info` (default), `warn` or `error`; per-request logs are `debug`, and `compose.yaml` sets `debug` for development.
- `PORT`: port to listen on (default `8082`).
- `LISTEN_ADDR`: address to bind to (default empty, all interfaces).
- `REQUEST_TIMEOUT`: Go duration after which each request is cut, propagated down the call chain (default `5s`).
- `BASE_URL`: path prefix for redirects, when served under a subpath (default empty).
- `ENV_PLATFORM`: `local` (default), `gcp`, `azure`, `aws`, `onprem` or `alibaba`; only changes the banner.
- `FRONTEND_MESSAGE`: optional banner text.
- `CYMBAL_BRANDING`: `true` for the alternative branding (default `false`).
- `ENABLE_SINGLE_SHARED_SESSION`: `true` makes every visitor share one session (default `false`).
- `AD_SERVICE_ADDR`, `CART_SERVICE_ADDR`, `CHECKOUT_SERVICE_ADDR`, `CURRENCY_SERVICE_ADDR`, `PRODUCT_CATALOG_SERVICE_ADDR`, `RECOMMENDATION_SERVICE_ADDR`, `SHIPPING_SERVICE_ADDR`: `host:port` of each service it calls (required).

## Behind TLS

The shop serves plain HTTP: TLS ends at the public entrance of the cluster, which forwards each request with `X-Forwarded-Proto: https`, written over whatever the client sent. Only then are the cookies `Secure` and the responses carry HSTS (`Strict-Transport-Security`, a year, this host only). Inside the cluster the proxy of the caller says `http`, so the load of the experiment, which calls `frontend` by plain HTTP, gets cookies that it sends back. A client that sends `X-Forwarded-Proto: https` by hand only gets cookies that its own plain HTTP won't send back.

## Testing and coverage

Runs the tests once and leaves in `reports/` what came out: the report of the tests (`test/`), the coverage (`coverage.txt`, in % of the statements, without `genproto/`) and the output (`test.log`). **Blocking**: it fails, here and in the CI, if a test fails, if there is none or if the coverage is under **70 %** (`MINIMUM_COVERAGE` in `Dockerfile.dev`).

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

It reports **one intentional finding**, left on purpose to show that the linter works in CI: `S1002` (redundant comparison with a boolean) in the `PORT` check of `main()` (`main.go`). Do not fix it.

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
docker build -t frontend:prod .
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock aquasec/trivy:0.77.0 \
  image --scanners vuln,secret --image-config-scanners misconfig frontend:prod
```

```bash
docker build -f Dockerfile.dev --no-cache-filter vulncheck-run --target vulncheck .
```
