# Security and resilience of microservices on Kubernetes

*[Español](README.es.md)*

The repository of a master's thesis: it measures what security and resilience cost, and what they give, in a shop of microservices on Kubernetes: performance, isolation and recovery from faults.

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

The **Protocol Buffers descriptions** are in the [`./protos` folder](/protos/README.md).

| Service | Language | Description |
| --- | --- | --- |
| [frontend](/src/frontend/README.md) | Go | Exposes an HTTP server to serve the website. Does not require signup or login, and generates a session ID for each user. |
| [cartservice](/src/cartservice/README.md) | C# | Stores the items of the user's cart in Redis and retrieves them. |
| [productcatalogservice](/src/productcatalogservice/README.md) | Go | Provides the list of products from a JSON file, and the ability to search them and get one. |
| [currencyservice](/src/currencyservice/README.md) | Node.js | Converts one money amount to another currency. Uses real values from the European Central Bank. It is the service with the most requests per second. |
| [paymentservice](/src/paymentservice/README.md) | Node.js | Charges the given credit card (mock) with the given amount and returns a transaction ID. |
| [shippingservice](/src/shippingservice/README.md) | Go | Gives shipping cost estimates based on the cart. Ships items to the given address (mock). |
| [emailservice](/src/emailservice/README.md) | Python | Sends users an order confirmation email (mock). |
| [checkoutservice](/src/checkoutservice/README.md) | Go | Retrieves the user's cart, prepares the order and orchestrates the payment, the shipping and the email notification. |
| [recommendationservice](/src/recommendationservice/README.md) | Python | Recommends other products based on what is in the cart. |
| [adservice](/src/adservice/README.md) | Java | Provides text ads based on given context words. |

## Screenshots

| Home Page                                                                                                         | Checkout Screen                                                                                                    |
| ----------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------ |
| [![Screenshot of store homepage](/docs/img/online-boutique-frontend-1.png)](/docs/img/online-boutique-frontend-1.png) | [![Screenshot of checkout screen](/docs/img/online-boutique-frontend-2.png)](/docs/img/online-boutique-frontend-2.png) |

## The experiment

**The same shop is compared in four versions,** the scenarios. Each factor is put in or taken out whole, and everything else is the same: the images, the load and the machines.

| | Without resilience | With resilience |
|---|---|---|
| **Without security** | **A**, the base | **C** |
| **With security** | **B** | **D**, both |

There are two supporting variants: **A0** is A without the mesh, to isolate its cost, and **C′** is C without the circuit breaker, to isolate what it gives.

| | In all four | [Security](/kustomize/components/security/README.md) (B and D) | [Resilience](/kustomize/components/resilience/README.md) (C and D) |
|---|---|---|---|
| **Where it runs** | 10 services and Redis, on the machines of the `app` pool | | 2 replicas of each service (but Redis), spread over the nodes, and PDBs |
| **Life cycle** | The probes | | A pause of 5 s before stopping, and a `startupProbe` every second |
| **Resources** | The shop, without requests or limits | requests and limits, `LimitRange` and `ResourceQuota` | |
| **Mesh** | Istio, without retries and with 1 s per call to the catalog | mTLS `STRICT` and `AuthorizationPolicy` | Circuit breaker of the catalog |
| **Admission and network** | Open network | NetworkPolicy, Pod Security `restricted`, seccomp, no token of the API, and Kyverno | |

**The hypotheses,** what is to be shown:

- **H1, security is cheap:** B and D are no slower than A and C, and use no more CPU. It is measured with the **p95** (the time under which 95 % of the pages fall) and with the CPU per page, and the difference has to stay within ±10 %.
- **H2, security stops the intruder:** a pod without permission that tries to read the carts in Redis succeeds in A and C, but never in B and D. It is **lateral movement**: jumping from a compromised pod to another service.
- **H3, the limits protect from the noisy neighbor:** when another pod takes the CPU of the node, the user hardly notices in B and D, and does in A and C.
- **H4, the recovery from faults,** measured with the **MTTR** (*Mean Time to Repair*):
  - **H4a:** with resilience, the user recovers sooner and fewer purchases fail.
  - **H4b:** security may make the recovery longer, because a new pod goes through more steps when it is created. It is measured, not taken as zero.
  - **H4c:** the circuit breaker reduces the errors of a **gray failure** (a replica that fails the user while Kubernetes sees it healthy). C is compared with C′, and the circuit breaker is the only difference between them.

**The experiments,** which put them to the test:

| | What is done | Where it is told |
|---|---|---|
| **E1**, performance (H1) | Three steps of load, without faults: half, once and one and a half times the rate of the campaign | [`k6/`](/k6/README.md) |
| **E2**, a pod goes down (H4a and H4b) | A pod of the catalog is killed while a user buys | [`chaos/`](/chaos/README.md) |
| **E2b**, gray failure (H4c) | A replica of the catalog stops answering for 90 s and still passes its probes | [`chaos/`](/chaos/README.md) |
| **E3**, isolation (H2 and H3) | An intruder tries to read the carts, and a noisy neighbor takes the CPU of a node for 2 min | [`isolation/`](/isolation/README.md) |

What the user sees is measured by the **witness**: every 0.5 s a new simulated user starts, makes a purchase and writes down each page. What the pilot in kind gave is in [`campaign/`](/campaign/README.md#what-the-pilot-gave).

## Where to start reading

Each folder explains its technology, how it is used here and the commands to try it. In this order, each one only needs those before it:

| | Folder | What you learn |
|---|---|---|
| 1 | [`kind/`](/kind/README.md) | Bringing the cluster up, the pieces of Kubernetes, the node pools, and looking at what happens |
| 2 | [`values/`](/values/README.md) | The network (Cilium) and the mesh (Istio), with the settings of each tool |
| 3 | [`kustomize/`](/kustomize/README.md) | How the scenarios come out of a common base |
| 4 | [`security`](/kustomize/components/security/README.md), [`policies`](/kustomize/policies/README.md) and [`resilience`](/kustomize/components/resilience/README.md) | The two factors, piece by piece, and the policies of Kyverno |
| 5 | [`argocd/`](/argocd/README.md) and its [tools](/argocd/tools/README.md) | GitOps: how what is in git gets to the cluster, a [scenario](/argocd/README.md#a-scenario), [production](/argocd/README.md#production) and the autoscaler |
| 6 | [`observability/`](/observability/README.md) | Prometheus and Grafana: who measures what, and where to see it |
| 7 | [`k6/`](/k6/README.md) | The load, the witness and the recovery times |
| 8 | [`chaos/`](/chaos/README.md) and [`isolation/`](/isolation/README.md) | The faults, the intruder and the noisy neighbor |
| 9 | [`campaign/`](/campaign/README.md) and [`analysis/`](/analysis/README.md) | Everything together, repeated and with statistics |
| 10 | [`ci/`](/ci/README.md) and its [workflows](/.github/workflows/README.md) | The CI, the CD and the signature of the images |
| 11 | [`terraform/`](/terraform/README.md) | Azure: the cluster as code, a session, and [**the limits of the account and what they decided**](/terraform/README.md#what-azure-doesnt-allow-and-what-it-decided) |
| 12 | [`entrance/`](/entrance/README.md) | The public entrance, with TLS |

## Quickstart

### Local development (Docker Compose)

[`compose.yaml`](/compose.yaml) runs the 10 services (and `redis-cart`) with hot reload, built from each one's `Dockerfile.dev`:

```sh
docker compose up --build
```

The shop is then at `http://localhost:8082`. `docker compose up <service>` starts a single service and the services it depends on. Each service's README (`src/<service>/README.md`) has the commands for the tests, the coverage, the linter and the format, which run as stages of its `Dockerfile.dev` (`docker build -f Dockerfile.dev --target <stage> .`).

### Devcontainers

Each service has a devcontainer in [`.devcontainer/<service>`](/.devcontainer/README.md) that reuses its `compose.yaml` service; open it from VS Code with *Dev Containers: Reopen in Container*. It is the recommended way to work on a service: it starts it with hot reload and gives access to the host's Docker, so every command in the service READMEs runs from inside.

### End-to-end tests

[`e2e/`](/e2e/README.md) runs the shop with the production images and checks it with [k6](https://k6.io) (`./e2e/run.sh`).

### Kubernetes

From nothing to a measured scenario, from the root of the repository. The first time, before it, [what the computer needs](/kind/README.md#what-it-needs).

**1. The cluster,** with Argo CD and the tools. It is ready when each tool is `Synced` and `Healthy`, in a few minutes. The `boutique-*` ones are `OutOfSync` and `Missing`: they are the scenarios, and none has been asked for yet.

```sh
./kind/up.sh
kubectl get applications -n argocd
```

**2. A scenario,** D, from scratch (less than a minute):

```sh
python3 argocd/scenario.py up boutique-d
kubectl get pods -n boutique-d -o wide      # all 2/2: the app and its proxy
```

**3. A short run** (~3 min): the load, the witness and a pod of the catalog that is killed one minute into the measurement. At the end it says how long it took to recover, and leaves the data in `results/test/`. While it runs, it can be seen in [Grafana](#the-web-pages).

```sh
FAULT=chaos/e2-pod-kill.yaml FAULT_AT=1m WARMUP=30s DURATION=2m k6/run.sh boutique-d test
```

**4. Take it down.** The tools stay, ready for the next one:

```sh
python3 argocd/scenario.py down boutique-d
```

The same with `boutique-a` shows the difference: without a second replica, purchases of the witness fail until the new pod is ready.

**The shop alone,** without the mesh or any factor of the experiment, is good for trying Kubernetes by hand:

```sh
kubectl create namespace boutique
kubectl apply -k kustomize/base -n boutique
kubectl get pods -n boutique
kubectl delete namespace boutique           # takes it down
```

In AKS it is the same: the same scenarios and the same images, from the registry of GitHub. What changes is who creates the cluster ([`terraform/`](/terraform/README.md#a-session)).

## The web pages

Nothing in the cluster can be seen from outside. **`kubectl port-forward`** opens a port of this computer towards a Service or a pod of the cluster. Each command keeps its terminal busy while it is in use, and Ctrl+C closes it.

| Page | Command | Address | What it shows |
|---|---|---|---|
| **The shop** of a scenario | `kubectl port-forward -n boutique-d svc/frontend 8082:80` | <http://localhost:8082> | What a customer sees. With `docker compose`, the same address, without this command |
| **Grafana** | `kubectl port-forward -n monitoring svc/kube-prometheus-stack-grafana 3000:80` | <http://localhost:3000/dashboards> | [The four dashboards](/observability/README.md#grafana) of the experiment |
| **Prometheus** | `kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090:9090` | <http://localhost:9090/query> | [Any metric](/observability/README.md#prometheus), and in `/targets`, whether it can read everyone |
| **Argo CD** | `kubectl port-forward -n argocd svc/argocd-server 8080:80` | <http://localhost:8080> | [What is deployed](/argocd/README.md#the-web-page), with the tree of each application |
| **The Istio proxy** of a pod | `kubectl port-forward -n boutique-d deploy/frontend 15000:15000` | <http://localhost:15000> | [What that proxy knows](/values/README.md#istio-the-mesh): its destinations, and which one it has ejected |

None asks for a password: only someone who already has access to the cluster can open them. And those that are on the internet:

| Page | What it shows |
|---|---|
| [GitHub Actions](https://github.com/pgr866/microservices-demo/actions) | [Each workflow](/.github/workflows/README.md#see-them-and-launch-them) and its logs |
| [The packages](https://github.com/pgr866?tab=packages) | The published images, with their signatures |
| [Production](https://boutique-tfm.spaincentral.cloudapp.azure.com) | The shop in AKS, only during a session that has it |
| [The Azure portal](https://portal.azure.com) | The cluster, and in *Cost Management*, what has been spent |

## Documentation

- [Architecture decision records](/docs/adr/README.md), with the decisions behind the platform and the experiment.
- [Notes](/docs/notes/README.md), one per topic: what it is, how it fails and how it is measured.
- [Fault catalog](/docs/fault-catalog.md), with every fault provoked on purpose. «Fault 20» is its number there.
