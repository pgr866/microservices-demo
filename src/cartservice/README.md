# cartservice

The Cart service stores the items in a user's shopping cart in Redis (falling back to an in-memory store if `REDIS_ADDR` isn't set) and exposes it via gRPC.

## Build and run in production

```bash
docker build -t cartservice:prod .
docker run --rm -p 7070:7070 -e ASPNETCORE_HTTP_PORTS=7070 cartservice:prod
```

## Development

The recommended way is the service's devcontainer (`.devcontainer/cartservice`): in VS Code, run *Dev Containers: Reopen in Container* and select `cartservice`. It starts the service with hot reload and gives you every tool used in this document.

The Docker commands of the following sections are stages of `Dockerfile.dev`; run every command from the service folder, `src/cartservice`.

Without the devcontainer, start it with hot reload using Compose **from the repo root**:

```bash
docker compose up cartservice
```

Also starts `redis-cart`, the same Redis it uses in the cluster.

## Manual test request

Calls `AddItem` to put a product in a user's cart, then `GetCart` to return that cart as JSON:

```bash
docker exec cartservice grpcurl -plaintext -import-path /protos -proto demo.proto \
  -d '{"user_id": "user-1", "item": {"product_id": "OLJCESPC7Z", "quantity": 2}}' \
  localhost:7070 hipstershop.CartService/AddItem

docker exec cartservice grpcurl -plaintext -import-path /protos -proto demo.proto \
  -d '{"user_id": "user-1"}' \
  localhost:7070 hipstershop.CartService/GetCart
```

## Configuration

- `LOG_LEVEL`: `debug`, `info` (default), `warn` or `error`; per-request logs are `debug`, and `compose.yaml` sets `debug` for development.
- `ASPNETCORE_HTTP_PORTS`: port to listen on (default `8080`, the ASP.NET Core one).
- `REDIS_ADDR`: `host:port` of Redis; without it, carts are kept in memory and lost on restart.

## Testing and coverage

Runs the tests once and leaves in `reports/` what came out: the report of the tests (`test/`), the coverage (`coverage.txt`, in % of the lines, the total of Coverlet) and the output (`test.log`). **Blocking**: it fails, here and in the CI, if a test fails, if there is none or if the coverage is under **70 %** (`MINIMUM_COVERAGE` in `Dockerfile.dev`).

```bash
docker build -f Dockerfile.dev --target test --output type=local,dest=. .
```

## Linting

Runs `dotnet format --verify-no-changes`. **Non-blocking**: the CI shows what it finds as warnings next to the code, and never fails for it.

It reports **one intentional finding**, left on purpose to show that the linter works in CI: `WHITESPACE` (extra spaces before `;`) in the `RequireUserId(...)` call of `EmptyCart` (`src/services/CartService.cs`). Do not fix it.

```bash
docker build -f Dockerfile.dev --target lint .
```

## Formatting

Formats the code in place with `dotnet format`, the same tool the linter runs with `--verify-no-changes`.

Since it is the same tool, it also fixes the intentional linter finding: discard that change with `git checkout -- src/services/CartService.cs`.

```bash
docker build -f Dockerfile.dev --target format --output type=local,dest=. .
```

## Dependencies

Lists the NuGet packages that are outdated, vulnerable or deprecated; to update one, change its version in the `.csproj`.

```bash
docker build -f Dockerfile.dev --target dependencies .
```

## Generated code

`src/protos/Cart.proto` is the cart part of `protos/demo.proto`, from which `Grpc.Tools` generates the C# code on every build. After changing the `.proto`, copy the change there by hand.

## Vulnerability scan

Builds the production image and scans it with Trivy, for vulnerabilities and secrets and for misconfigurations in its build instructions. The CI does it in every pull request and **only informs** ([`ci/`](../../ci/README.md#the-images)); the CD will run it with `--severity CRITICAL --exit-code 10`, **blocking** the promotion of the image (with 1, the code of an error, not being able to look would be the same as finding something). The image is a single file with its libraries inside, which Trivy doesn't see: the CI gives it their list, from the stage `builder`.

```bash
docker build -t cartservice:prod .
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock aquasec/trivy:0.76.2 \
  image --scanners vuln,secret --image-config-scanners misconfig cartservice:prod
```
