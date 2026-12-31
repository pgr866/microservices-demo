# The scope: limitations, optional and discarded

What the thesis has to say that it doesn't cover, what could be added and what isn't reconsidered.

## Limitations to mention in the thesis

- **A charge without compensation:** `PlaceOrder` charges and then ships. If the shipping fails, the charge isn't undone (it would need a *saga*; `paymentservice` has no refunds). It is the original design.
- **Latency of the mesh:** the proxies add latency in the 4 scenarios alike. It doesn't bias the comparisons, but the absolute values include it. In `kind`, at 20 pages/s, the median of a page went from 11 to ~30 ms and the CPU of the shop went up ~70 % (the block of the mesh); in AKS, with the variant A0 of E1.
- **Circuit breaker only in synchronous calls:** with message queues the resilience would be another (broker, retries of the consumer); it is left as future work, as is the HTTP version of the shop.
- **No management of secrets:** the app has no secrets.
- **Redis is a SPOF** in the 4 scenarios (1 replica, without replication).
- **Soft isolation:** namespaces with NetworkPolicy are soft multi-tenancy, not strong isolation (shared nodes).
- **The identity is given by whoever creates the pod:** a pod with the label and the service account of `cartservice` passes the NetworkPolicy, `STRICT` and the `AuthorizationPolicy` and reads the carts. What prevents it is RBAC (no service has a token or permission to create pods) and the trust in whoever deploys: the administrator, Argo CD and `istiod`, which can create Deployments in any namespace to deploy Gateways and signs the certificates.
- **The tool that provokes the faults can break everything:** the controller of Chaos Mesh can delete any pod and read any Secret of the cluster, and its agent is root on the nodes of the shop. It is limited to the scenarios only because it respects an annotation itself. It is acceptable in a cluster that lasts one session, not in one of production.
- **The job of the staging gets into the cluster as administrator:** the identity of GitHub is one, to install Argo CD, and what limits it is what the job itself says, three `kubectl` commands on the staging, and the review of the PR that changes it. A narrower identity would need a role of Kubernetes with its number, which can't go in git (ADR 0030).
- **Whoever can push to `main` rules the cluster:** the service account of Argo CD can do everything, and the limits of its projects are respected by itself. They stop a mistake, not a person; what protects is who can write in the repository.
- **The isolation is tested against one destination and one resource:** the intruder only tries to reach `redis-cart` (the other calls go by the same rules, but aren't measured one by one), and the neighbor only competes for the CPU, not for the memory, the disk or the network.
- **The load and what measures share a machine** in AKS (6 CPUs in all): k6, Prometheus, Argo CD, Istio and Kyverno are on one, and the shop on the other two. If they ran short of CPU it would be seen, but it isn't a machine per role. The two replicas of the DNS are there too.
- **What Microsoft manages isn't chosen:** the patch of Cilium, the system image of the machines and what there is in the *control plane* may change between the two sessions of the campaign. They are written down in each one, and the session is a block of the analysis.
- **No OpenTelemetry and no traces:** a decision of scope, so as not to alter what is measured.
- **A single cluster and a single provider:** the results depend on the hardware and on the managed Cilium of AKS.

## Stretch and optional

- **SLOs and alerts** (the first one if there is time left; 2-3 days): 1-2 SLOs (e.g. purchases completed by the witness and p95), Alertmanager rules by *burn rate* and a short runbook per alert. E2 and E2b should fire them.
- Management of secrets with External Secrets Operator and Azure Key Vault (the app has no secrets: with a demonstration one).
- Day-to-day operation: an upgrade of version without cutting the service (in AKS it would need one more machine than the account allows) and backup and restore with Velero.
- Argo Rollouts (canary deployment with analysis of metrics), better after the thesis.
- Loki + Alloy; Tetragon.
- A mini-operator with Kubebuilder (a CRD that declares a scenario of the experiment): the best exercise to understand controllers.
- Preparing CKA/CKAD/CKS (the syllabus fits; the exam costs ~$400, apart from the budget of Azure).
- Managed Postgres for `productcatalogservice` (only as a demonstration).

## Discarded (not to be reconsidered without a new reason)

- Ephemeral environments per PR (the staging of Task 10 covers the same) and an ephemeral cluster per merge.
- Formal releases: `git tag` is enough when the SHA of the campaign is frozen.
- Flux, or Flux besides Argo CD.
- The Terraform plan as a comment in each PR (ADR 0018), checkov and tflint (Task 6).
- Copying `src/` to a new repository.
- Keeping the cart in a database: there are no user accounts, so Redis with expiry is the right design.
- Testcontainers for `cartservice` (`cart-concurrent.js` and `redis-down.js` cover it).
- Hubble L7, ACNS and OpenTelemetry. (The mesh adds latency too, but it is an object of study and is the same in the 4 scenarios; Hubble L7 would only observe.)
- The mesh as a third factor (2×2×2) or only in C and D (see [the factors](experiment.md#factors-a-22-design)). Linkerd (its stable versions are paid for), the mesh of Cilium (in managed AKS circuit breakers can't be configured) and the Istio add-on of AKS as first choice (`kind` and AKS have to be identical; it stays in reserve, Task 4). Istio ambient: the add-on of AKS doesn't support it, and over the managed Cilium it needs settings that perhaps can't be touched.
- Three projects (gRPC, HTTP and queues): only Online Boutique in gRPC is done. If it ends up being required, it is migrated to HTTP after the campaign and repeated (the pipeline of the experiment makes it cheap), which gives a comparison of protocols with the same business logic.
- Workflow and Schedule of Chaos Mesh (their clock starts with the object, not with k6, and they don't check that the fault happens) and its dashboard.
- k6 Operator (a Job is enough) and `vm.overcommit_memory` (without `fork` it isn't needed).
- ingress-nginx: retired since March 2026; Gateway API is used.
- Scaling to 0 the scenarios that aren't being measured, automatic sync in the scenarios during the campaign and `Replace=true` in Argo CD (ADR 0008).
- Kyverno with `failurePolicy: Ignore` (a Kyverno that is down would open B and D without anyone seeing it) and its `ClusterPolicy` (since 1.20 they aren't applied; `ValidatingPolicy` is used).
