# Security and resilience of microservices on Kubernetes

The repository of a master's thesis: it measures what security and resilience cost, and what they give, to a shop of microservices on Kubernetes, in performance, isolation and recovery from faults.

The system under test is a fork of [Online Boutique](https://github.com/GoogleCloudPlatform/microservices-demo), Google's demo of an online shop, where users browse products, add them to the cart and buy them.

## Architecture

**Online Boutique** is composed of 10 microservices written in different
languages that talk to each other over gRPC.

```mermaid
flowchart TD
    frontend --> adservice
    frontend --> recommendationservice
    frontend --> productcatalogservice
    frontend --> cartservice
    frontend --> shippingservice
    frontend --> currencyservice
    frontend --> checkoutservice
    recommendationservice --> productcatalogservice
    checkoutservice --> productcatalogservice
    checkoutservice --> cartservice
    checkoutservice --> shippingservice
    checkoutservice --> currencyservice
    checkoutservice --> paymentservice
    checkoutservice --> emailservice
    cartservice --> redis[(redis-cart)]
```

Find **Protocol Buffers Descriptions** at the [`./protos` directory](/protos).

| Service                                              | Language      | Description                                                                                                                       |
| ---------------------------------------------------- | ------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| [frontend](/src/frontend)                           | Go            | Exposes an HTTP server to serve the website. Does not require signup/login and generates session IDs for all users automatically. |
| [cartservice](/src/cartservice)                     | C#            | Stores the items in the user's shopping cart in Redis and retrieves it.                                                           |
| [productcatalogservice](/src/productcatalogservice) | Go            | Provides the list of products from a JSON file and ability to search products and get individual products.                        |
| [currencyservice](/src/currencyservice)             | Node.js       | Converts one money amount to another currency. Uses real values fetched from European Central Bank. It's the highest QPS service. |
| [paymentservice](/src/paymentservice)               | Node.js       | Charges the given credit card info (mock) with the given amount and returns a transaction ID.                                     |
| [shippingservice](/src/shippingservice)             | Go            | Gives shipping cost estimates based on the shopping cart. Ships items to the given address (mock)                                 |
| [emailservice](/src/emailservice)                   | Python        | Sends users an order confirmation email (mock).                                                                                   |
| [checkoutservice](/src/checkoutservice)             | Go            | Retrieves user cart, prepares order and orchestrates the payment, shipping and the email notification.                            |
| [recommendationservice](/src/recommendationservice) | Python        | Recommends other products based on what's given in the cart.                                                                      |
| [adservice](/src/adservice)                         | Java          | Provides text ads based on given context words.                                                                                   |

## Screenshots

| Home Page                                                                                                         | Checkout Screen                                                                                                    |
| ----------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------ |
| [![Screenshot of store homepage](/docs/img/online-boutique-frontend-1.png)](/docs/img/online-boutique-frontend-1.png) | [![Screenshot of checkout screen](/docs/img/online-boutique-frontend-2.png)](/docs/img/online-boutique-frontend-2.png) |

## Quickstart

### Local development (Docker Compose)

[`compose.yaml`](/compose.yaml) runs the 10 services (plus `redis-cart`) with hot reload, built from each service's `Dockerfile.dev`:

```sh
docker compose up --build
```

The shop is then at `http://localhost:8082`. `docker compose up <service>` starts a single service and the services it depends on. Each service's README (`src/<service>/README.md`) has the commands for tests, coverage, linter and formatting, which run as stages of its `Dockerfile.dev` (`docker build -f Dockerfile.dev --target <stage> .`).

### Devcontainers

Each service has a devcontainer in [`.devcontainer/<service>`](/.devcontainer) that reuses its `compose.yaml` service; open it from VS Code with *Dev Containers: Reopen in Container*. It is the recommended way to work on a service: it starts it with hot reload and gives access to the host's Docker, so every command in the service READMEs runs from inside. The group that owns the Docker socket (`DOCKER_GID`) is found on every start: the devcontainer's `initializeCommand` writes it to `.env`. The one thing to set on the host is `BUILDX_BAKE_ENTITLEMENTS_FS=0`, in the environment VS Code starts from (e.g. in `~/.profile`): Compose builds with Bake, which otherwise refuses to read the Dockerfile that the Dev Containers extension generates outside the build context.

### End-to-end tests

[`e2e/`](/e2e/README.md) runs the shop with the production images and checks it with [k6](https://k6.io) (`./e2e/run.sh`).

### Kubernetes

[`kind/`](/kind/README.md) creates a local multi-node cluster, set up like the AKS one, with Argo CD and the tools (`./kind/up.sh`). To try the shop there, with the images of the registry of GitHub and without any factor of the experiment:

```sh
kubectl create namespace boutique
kubectl apply -k kustomize/base -n boutique
kubectl get pods -n boutique
```

[`kustomize/`](/kustomize/README.md) builds the four scenarios of the experiment from that common base, each in a namespace of its own, and Argo CD deploys them ([`argocd/`](/argocd/README.md#a-scenario)). In AKS, whose infrastructure is in [`terraform/`](/terraform/README.md), the images come from the registry of GitHub, as in kind, and [`azure/`](/azure/README.md) asks the cluster, in each session, whether it is what the experiment needs.

[`k6/`](/k6/README.md) loads a scenario as the experiment does, from inside the cluster: the load at a constant rate, a user who watches, and the calibration of the rate (`k6/run.sh boutique-a a-1`). [`chaos/`](/chaos/README.md) holds the faults provoked meanwhile, with Chaos Mesh: a pod that is killed, and a replica that stops answering while Kubernetes sees it healthy. [`isolation/`](/isolation/README.md) holds an intruder that tries to read the carts and a noisy neighbor that takes the CPU of its node. [`campaign/`](/campaign/README.md) runs all of it, on every scenario and several times, with one command, and says what is missing. [`observability/`](/observability/README.md) is what Prometheus and Grafana read and show. [`argocd/`](/argocd/README.md) is what Argo CD deploys from this repository: the tools, with the settings of [`values/`](/values), and each scenario when a run asks for it. [`autoscaling/`](/autoscaling/README.md) is a demo apart, out of the experiment: the autoscaler of `frontend`, with the same load without it and with it.

## Documentation

- [Development](/docs/development-guide.md) to learn how to run and develop this app locally.
- [Architecture decision records](/docs/adr/README.md) for the decisions behind the platform and the experiment.
