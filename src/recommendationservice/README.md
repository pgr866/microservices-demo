# recommendationservice

The Recommendation service returns up to five random products from the product catalog, excluding whatever products are already in the request.

## Build and run in production

Needs `productcatalogservice` reachable on `localhost:3550` (e.g. `docker compose up -d --wait productcatalogservice` from the repo root).

```bash
docker build -t recommendationservice:prod .
docker run --rm --network host -e PORT=8081 -e PRODUCT_CATALOG_SERVICE_ADDR=localhost:3550 recommendationservice:prod
```

## Development

The recommended way is the service's devcontainer (`.devcontainer/recommendationservice`): in VS Code, run *Dev Containers: Reopen in Container* and select `recommendationservice`. It starts the service with hot reload and gives you every tool used in this document.

The Docker commands of the following sections are stages of `Dockerfile.dev`; run every command from the service folder, `src/recommendationservice`.

Without the devcontainer, start it with hot reload using Compose **from the repo root**:

```bash
docker compose up recommendationservice
```

Also starts `productcatalogservice`, which it depends on.

## Manual test request

Calls `ListRecommendations` and returns the recommended product IDs as JSON:

```bash
docker exec recommendationservice grpcurl -plaintext -import-path /protos -proto demo.proto \
  -d '{"user_id": "user-1", "product_ids": ["OLJCESPC7Z"]}' \
  localhost:8081 hipstershop.RecommendationService/ListRecommendations
```

## Configuration

- `LOG_LEVEL`: `debug`, `info` (default), `warn` or `error`; per-request logs are `debug`, and `compose.yaml` sets `debug` for development.
- `PORT`: port to listen on (default `8081`).
- `PRODUCT_CATALOG_SERVICE_ADDR`: `host:port` of the service it calls (required).
- `MAX_WORKERS`: threads serving calls at once (default `50`; must be a positive integer, or the service exits at startup with one JSON log line). Up to twice that many calls are admitted; any further call gets `RESOURCE_EXHAUSTED` at once instead of waiting in an unbounded queue until its deadline expires.

## Testing and coverage

Runs the tests once and leaves in `reports/` what came out: the report of the tests (`test/`), the coverage (`coverage.txt`, in % of lines and branches, the total of coverage.py) and the output (`test.log`). **Blocking**: it fails, here and in the CI, if a test fails, if there is none or if the coverage is under **70 %** (`MINIMUM_COVERAGE` in `Dockerfile.dev`).

```bash
docker build -f Dockerfile.dev --target test --output type=local,dest=. .
```

## Linting

Runs `ruff check`. **Non-blocking**: the CI shows what it finds as warnings next to the code, and never fails for it.

It reports **one intentional finding**, left on purpose to show that the linter works in CI: `SIM210` (redundant `True if ... else False`) in `start()` (`recommendation_server.py`). Do not fix it.

```bash
docker build -f Dockerfile.dev --target lint .
```

## Formatting

Formats the code in place with `ruff format`. **Non-blocking**: informative only, never fails the CI.

```bash
docker build -f Dockerfile.dev --target format --output type=local,dest=. .
docker build -f Dockerfile.dev --target format-check .
```

## Dependencies

Regenerates `requirements.txt` from `requirements.in` with the latest versions and the hash of every file of each package, which the image builds check (`--require-hashes`); the direct dependencies are pinned by hand in the `.in` files.

```bash
docker build -f Dockerfile.dev --target dependencies --output type=local,dest=. .
```

## Generated code

`demo_pb2.py` and `demo_pb2_grpc.py` are generated from `protos/demo.proto` by `genproto.sh`. Regenerate them after changing the `.proto`:

```bash
docker build -f Dockerfile.dev --target codegen --build-context protos=../../protos --output type=local,dest=. .
```

## Vulnerability scan

Builds the production image and scans it with Trivy, for vulnerabilities and secrets and for misconfigurations in its build instructions. The CI does it in every pull request and **only informs** ([`ci/`](../../ci/README.md#the-images)); the CD will run it with `--severity CRITICAL --exit-code 10`, **blocking** the promotion of the image (with 1, the code of an error, not being able to look would be the same as finding something).

```bash
docker build -t recommendationservice:prod .
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock aquasec/trivy:0.76.2 \
  image --scanners vuln,secret --image-config-scanners misconfig recommendationservice:prod
```
