**Online Boutique** is a cloud-first microservices demo application.  The application is a
web-based e-commerce app where users can browse items, add them to the cart, and purchase them.

Google uses this application to demonstrate how developers can modernize enterprise applications using Google Cloud products, including: [Google Kubernetes Engine (GKE)](https://cloud.google.com/kubernetes-engine), [Cloud Service Mesh (CSM)](https://cloud.google.com/service-mesh), [gRPC](https://grpc.io/), [Cloud Operations](https://cloud.google.com/products/operations), [Spanner](https://cloud.google.com/spanner), [Memorystore](https://cloud.google.com/memorystore), [AlloyDB](https://cloud.google.com/alloydb), and [Gemini](https://ai.google.dev/). This application works on any Kubernetes cluster.

If you’re using this demo, please **★Star** this repository to show your interest!

**Note to Googlers:** Please fill out the form at [go/microservices-demo](http://go/microservices-demo).

## Architecture

**Online Boutique** is composed of 11 microservices written in different
languages that talk to each other over gRPC.

[![Architecture of
microservices](/docs/img/architecture-diagram.png)](/docs/img/architecture-diagram.png)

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

[`kind/`](/kind/README.md) creates a local multi-node cluster with Cilium, set up like the AKS one (`./kind/up.sh`), and `./kind/load-images.sh` builds the images of the 10 services and loads them into its nodes. Then:

```sh
kubectl create namespace boutique
kubectl apply -f kubernetes-manifests/ -n boutique
kubectl get pods -n boutique
```

[`kubernetes-manifests/`](/kubernetes-manifests/README.md) is the shop as plain YAML, to deploy by hand. [`kustomize/`](/kustomize/README.md) builds the four scenarios of the experiment from a common base, each in a namespace of its own: scenario A, with the Istio mesh installed as in [`kind/README.md`](/kind/README.md#the-scenarios), is `kubectl apply -k kustomize/overlays/a`. In AKS, whose infrastructure is in [`terraform/`](/terraform/README.md), the images come from ACR, and [`azure/`](/azure/README.md) asks the cluster, in each session, whether it is what the experiment needs.

[`k6/`](/k6/README.md) loads a scenario as the experiment does, from inside the cluster: the load at a constant rate, a user who watches, and the calibration of the rate (`k6/run.sh boutique-a a-1`). [`chaos/`](/chaos/README.md) holds the faults provoked meanwhile, with Chaos Mesh: a pod that is killed, and a replica that stops answering while Kubernetes sees it healthy. [`isolation/`](/isolation/README.md) holds an intruder that tries to read the carts and a noisy neighbor that takes the CPU of its node. [`campaign/`](/campaign/README.md) runs all of it, on every scenario and several times, with one command, and says what is missing. [`observability/`](/observability/README.md) is what Prometheus and Grafana read and show. [`argocd/`](/argocd/README.md) is what Argo CD deploys from this repository: the tools, and each scenario when a run asks for it. [`autoscaling/`](/autoscaling/README.md) is a demo apart, out of the experiment: the autoscaler of `frontend`, with the same load without it and with it.

## Documentation

- [Development](/docs/development-guide.md) to learn how to run and develop this app locally.
- [Architecture decision records](/docs/adr/README.md) for the decisions behind the platform and the experiment.

## Demos featuring Online Boutique

- [Security hardening of the OnlineBoutique sample apps with the Docker Hardened Images (DHI)](https://medium.com/google-cloud/security-hardening-of-the-onlineboutique-sample-apps-with-docker-hardened-images-dhi-ca1fad348343)
- [alpine, distroless or scratch?](https://medium.com/google-cloud/alpine-distroless-or-scratch-caac35250e0b)
- [Platform Engineering in action: Deploy the Online Boutique sample apps with Score and Humanitec](https://medium.com/p/d99101001e69)
- [The new Kubernetes Gateway API with Istio and Anthos Service Mesh (ASM)](https://medium.com/p/9d64c7009cd)
- [Use Azure Redis Cache with the Online Boutique sample on AKS](https://medium.com/p/981bd98b53f8)
- [Sail Sharp, 8 tips to optimize and secure your .NET containers for Kubernetes](https://medium.com/p/c68ba253844a)
- [Deploy multi-region application with Anthos and Google cloud Spanner](https://medium.com/google-cloud/a2ea3493ed0)
- [Use Google Cloud Memorystore (Redis) with the Online Boutique sample on GKE](https://medium.com/p/82f7879a900d)
- [Use Helm to simplify the deployment of Online Boutique, with a Service Mesh, GitOps, and more!](https://medium.com/p/246119e46d53)
- [How to reduce microservices complexity with Apigee and Anthos Service Mesh](https://cloud.google.com/blog/products/application-modernization/api-management-and-service-mesh-go-together)
- [gRPC health probes with Kubernetes 1.24+](https://medium.com/p/b5bd26253a4c)
- [Use Google Cloud Spanner with the Online Boutique sample](https://medium.com/p/f7248e077339)
- [Seamlessly encrypt traffic from any apps in your Mesh to Memorystore (redis)](https://medium.com/google-cloud/64b71969318d)
- [Strengthen your app's security with Cloud Service Mesh and Anthos Config Management](https://cloud.google.com/service-mesh/docs/strengthen-app-security)
- [From edge to mesh: Exposing service mesh applications through GKE Ingress](https://cloud.google.com/architecture/exposing-service-mesh-apps-through-gke-ingress)
- [Take the first step toward SRE with Cloud Operations Sandbox](https://cloud.google.com/blog/products/operations/on-the-road-to-sre-with-cloud-operations-sandbox)
- [Deploying the Online Boutique sample application on Cloud Service Mesh](https://cloud.google.com/service-mesh/docs/onlineboutique-install-kpt)
- [Anthos Service Mesh Workshop: Lab Guide](https://codelabs.developers.google.com/codelabs/anthos-service-mesh-workshop)
- [KubeCon EU 2019 - Reinventing Networking: A Deep Dive into Istio's Multicluster Gateways - Steve Dake, Independent](https://youtu.be/-t2BfT59zJA?t=982)
- Google Cloud Next'18 SF
  - [Day 1 Keynote](https://youtu.be/vJ9OaAqfxo4?t=2416) showing GKE On-Prem
  - [Day 3 Keynote](https://youtu.be/JQPOPV_VH5w?t=815) showing Stackdriver
    APM (Tracing, Code Search, Profiler, Google Cloud Build)
  - [Introduction to Service Management with Istio](https://www.youtube.com/watch?v=wCJrdKdD6UM&feature=youtu.be&t=586)
- [Google Cloud Next'18 London – Keynote](https://youtu.be/nIq2pkNcfEI?t=3071)
  showing Stackdriver Incident Response Management
- [Microservices demo showcasing Go Micro](https://github.com/go-micro/demo)
