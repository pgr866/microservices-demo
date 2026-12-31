# The system under test

The 10 services (tasks 1-3): the rules to change one, and how the shop behaves. Everything that was only for Google Cloud was removed, and the Locust load was replaced by k6. Each service has its README with all its commands, its tests, its hardened `Dockerfile`, its `Dockerfile.dev` and its devcontainer. **The code is frozen.**

## Rules for any change in a service

1. It compiles, starts and passes its tests.
2. No code specific to GCP and no OpenTelemetry. No dead code and no variables that nobody reads.
3. **Tests only of real logic that can be reached without a network,** with fakes in memory. The tests with the real services go in `e2e/`.
4. The generated code, out of the linter and of the coverage. The license headers are never touched.
5. **Production `Dockerfile`:** base by digest, with the Alpine version in the tag and the same one in the builder and in the final stage; a minimal final image without a package manager; dependencies verified by hash; a numeric user without privileges (`65532` in distroless, `1000` in Alpine); `HEALTHCHECK NONE`; no `COPY` with `--chown` in the final stage.
6. **Multi-stage `Dockerfile.dev`,** with the same stages in the 10: `test`, `lint`, `format`, `format-check`, `dependencies`, `codegen`, `reports` and, in Go, `race` and `vulncheck` (`cartservice` has no `format-check` or `codegen`). `reports` runs every check without failing and leaves what each one said; the others read their verdict from there. They are the ones that the CI uses. The last one, `dev`, is that of Compose and the devcontainer.
7. **Each service leaves on purpose a single finding of the linter,** to show that it works. Don't fix it: its README says which one it is.

| Services | Tests | Linter and format | Minimum coverage |
|---|---|---|---|
| `productcatalogservice`, `shippingservice` (Go) | `go test` | golangci-lint | 50 % |
| `checkoutservice`, `frontend` (Go) | `go test` | golangci-lint | 70 % |
| `paymentservice`, `currencyservice` (Node) | Jest | ESLint, Prettier | 70 % |
| `emailservice`, `recommendationservice` (Python) | pytest | ruff | 70 % |
| `adservice` (Java) | JUnit, JaCoCo | Checkstyle, google-java-format | 50 % |
| `cartservice` (C#) | xunit, Coverlet | `dotnet format` | 70 % |

Where it is 50 %, almost everything missing is the start of the server: lowering the minimum is preferred to excluding code.

## Behavior that affects the experiment

- **Ports:** `frontend` 8082, `paymentservice` 50052, `recommendationservice` 8081, `shippingservice` 50051, `emailservice` 8080.
- **gRPC errors,** the same in all: invalid request → `InvalidArgument`; state of the system → `FailedPrecondition`; a dependency down or saturated → `Unavailable`; another failure → `Internal`. The code of a dependency is never forwarded. `frontend` translates them to HTTP, and on a 5xx shows a generic message. In the analysis, 503 and 504 count together.
- **Deadline:** `frontend` cuts each request at 5 s, and the deadline goes down the whole chain.
- **Orderly shutdown** with SIGTERM in the 10: they finish what they have in 10 s.
- **Logs** in JSON. They **never** carry a card number, a CVV, an email or a session ID.
- **Redis:** each cart is a hash that expires after 48 h, and is written atomically. With Redis down, it fails at once. The health check of `cartservice` doesn't depend on Redis. Without a password on purpose: limiting who gets there is up to the NetworkPolicy.
- **`frontend`:** CSP, CSRF, cookies `HttpOnly` and `SameSite=Lax`, and `Secure` and HSTS only if the request came over TLS, which the public entrance says.

## End-to-end tests ([`e2e/`](../e2e/README.md))

A single suite, in k6, that comes in over HTTP through `frontend`: in each PR with the production images, in the staging as a Job, and its functions are the ones that the load uses (`e2e/lib/shop.js`). **A k6 script that breaks halfway exits with 0:** that is why they all go inside `whole()`.

## Development environment

`compose.yaml` brings the 10 services up with hot reload. What isn't obvious:

- After changing `package.json`: `docker compose down -v <service>` and then `up --build`.
- `adservice`: stop its container before launching the Gradle stages, which share the lock of `.gradle/`. No format on save: that of the editor gives another style.
- C#: the finding of the linter doesn't show in *Problems*, and saving `CartService.cs` removes it.
- Go: `go.lintTool` is `golangci-lint`; with `golangci-lint-v2` it looks for a program with that name.
- On Windows, the repository is cloned inside WSL2.
