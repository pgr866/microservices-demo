# End-to-end tests

*[Español](README.es.md)*

The whole shop with the production images of the 10 services, each run like in Kubernetes (read-only filesystem, no capabilities, no privilege escalation), and [k6](https://k6.io) going through `frontend` as a user would.

- `smoke.js`: every page and form. It checks a full purchase, the cart, the currency change, and errors that must reach the browser with the right status: unknown product 404, invalid form 422, expired card 400, empty cart 400, and a cross-site POST 403. It also checks the security headers, that the session cookie isn't `Secure` and there is no HSTS by plain HTTP and that both are there as the public entrance forwards a request over TLS (`X-Forwarded-Proto: https`), and that the session ID never shows up in the page.
- `cart-concurrent.js`: 50 users add the same product to the same cart at once, and the cart must end up with all 50 (atomic increments in Redis).
- `payment-hung.js`: run with `paymentservice` paused, so that it takes the call but never answers. The order must fail with 504 when the 5 s request deadline runs out, show no internal details, and keep the cart. When `run.sh` resumes it, `paymentservice` still processes that pending charge, so with `KEEP=1` its log shows a transaction with no order.
- `redis-down.js`: run with `redis-cart` stopped. The cart page must fail at once with 503, not wait out the deadline, and show no internal details.
- `load.js`: the load and the witness of the campaign ([`k6/`](../k6/README.md)), once: every page of the mix and a whole purchase. Nothing else executes them outside of the cluster.
- `lib/whole.js`: a script that breaks halfway fails. Without it, k6 writes the exception in its log and ends as passed, with the checks that never ran left out.
- `lib/shop.js`: the shop's pages and forms, one function each, with the nine products and the currencies of the shop. The load and the witness of the campaign ([`k6/`](../k6/README.md)) import it instead of copying it; in the cluster they get it from the ConfigMap `shop-lib`, which [`lib/kustomization.yaml`](lib/kustomization.yaml) generates for them.

Before k6 starts, the `ready` service waits, for up to 120 s, until every service answers its health check (gRPC `Health/Check` with `SERVING`, `/_healthz` for frontend, and the port of `redis-cart`), like the Kubernetes readiness probes. If a service doesn't answer, the run fails and names it.

## Run

```sh
./run.sh
```

`run.sh` builds the images, starts the shop and runs the five tests (pausing `paymentservice` and stopping `redis-cart` for the last two). It removes the containers at the end; set `KEEP=1` to keep the shop running. A failed check makes k6, and so `run.sh`, exit non-zero, and then the log of each service is in `logs/`, which otherwise would go with the containers.

The CI runs it in every pull request, and it blocks (job `shop` of [`ci.yaml`](../.github/workflows/ci.yaml)), with `BUILD=0`: the images already built, as they are, which are those it scans next ([`ci/README.md`](../ci/README.md#the-images)). [`compose.yaml`](compose.yaml) says how the ten are built; `IMAGES` and `TAG` change their registry and their tag.

With the shop running (`KEEP=1`), a single test:

```sh
docker compose run --rm k6 run smoke.js
```

## Run in Kubernetes

`kustomization.yaml` runs `smoke.js` and then `cart-concurrent.js`, the tests that need no fault injected, as a Job (`job.yaml`, with the copy of k6 that the CD keeps and signs: B and D ask for the signature) in the namespace of the shop under test and against its `frontend` Service, with the same scripts from a ConfigMap. Its NetworkPolicy lets k6 reach `frontend` (and DNS, and `istiod` for its Istio proxy) also under the `deny-all` policy of the hardened scenario, and lets Prometheus read its proxy. The Job runs on the `carga` node pool, as k6 will in the campaign: it tolerates the taint of that pool and selects it by its label ([`kind/README.md`](../kind/README.md#node-pools)). From the repo root:

```sh
kubectl apply -k e2e -n <namespace>
kubectl logs -f job/e2e -n <namespace> --pod-running-timeout=2m
kubectl wait --for=condition=complete --timeout=10s job/e2e -n <namespace>
kubectl delete -k e2e -n <namespace>
```

`kubectl wait` fails unless every check passed. The Job is not retried (`backoffLimit: 0`); to run it again, delete it first.
