# The four scenarios with Kustomize

The second block of Task 8, which closes Task 4: the components of the two factors and what the mesh adds in the four scenarios, one overlay per scenario (A to D) and the variants A0 and C′, a check of what each one renders in CI, and their validation in kind. How the pieces compose, what the namespace of an overlay changes inside each object, how to see exactly what each factor adds, and where Kustomize and `kubectl` fail again without a word. Everything was done with `kubectl` on the kind cluster on 2026-12-01, with Istio and Kyverno installed as in [`kind/README.md`](../../kind/README.md#istio), the watch pod and a load of 20 page loads a second ([`kind/load/`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#load-the-shop)). The faults provoked are in the [fault catalog](../fault-catalog.md) (28 to 31); the commands, in [`kind/README.md`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#the-scenarios) and [`kustomize/README.md`](../../kustomize/README.md). This note keeps the model, the measurements and what they mean for the experiment.

## What it is

**A component and an overlay.** A component is a reusable set of changes, objects to add and patches to apply, that several kustomizations take: one per factor (`security`, `resilience`) and one for what the mesh adds in the four scenarios (`mesh`). An overlay is a kustomization that takes the base, creates its namespace, lists its components and sets its namespace on everything: one per scenario. A Compose project with a base file and override files per environment works much the same, except that a component can't be used on its own, and its patches apply to whatever the overlay has gathered.

| Overlay | Namespace | Components | Used in |
|---|---|---|---|
| `a` | `boutique-a` | mesh | Every experiment |
| `b` | `boutique-b` | mesh, security | Every experiment |
| `c` | `boutique-c` | mesh, resilience | Every experiment |
| `d` | `boutique-d` | mesh, security, resilience | Every experiment |
| `a0` | `boutique-a0` | none | The performance test (E1) only: the cost of the mesh itself |
| `c-prime` | `boutique-c-prime` | mesh, resilience, with the circuit breaker deleted | The gray failure (E2b) only: the effect of the circuit breaker alone |

**The order.** Kustomize first gathers the `resources` (the base and the namespace), then applies each component in the order listed, each one to everything gathered so far, and last the overlay's own fields: its patches, and the namespace. A component sees only what came before it: the deletion of the circuit breaker, placed in a component before `resilience`, failed the render (`no resource matches strategic merge patch`); in the overlay of C′, after every component, it works. The two factors touch different fields, so D renders byte for byte the same with `security` before `resilience` or after.

**What the namespace of an overlay changes.** `namespace:` sets the namespace of every object, and renames a Namespace object to it (a Namespace named otherwise in the overlay comes out with the overlay's name). It never changes a name written inside a field: the host of a VirtualService, the identity of a caller, the namespace a NetworkPolicy selects, an address in a variable. The selectors of `istio-system` and `kube-system` in the NetworkPolicies must stay as they are, and they do; a rule that names the namespace of another scenario points there (fault 28). Hence short names everywhere: Istio reads `productcatalogservice` in the namespace of the rule, and `serviceAccounts: [frontend]` too (fault 24).

**What each factor adds, exactly.** A script, [`check_render.py`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kustomize/tests/check_render.py), rendered the six overlays, replaced the name of each namespace, and compared them field by field:

- **Security** (A to B, the same as C to D): 29 objects (12 `AuthorizationPolicy`, 14 NetworkPolicies, a `LimitRange`, a `ResourceQuota` and a `PeerAuthentication`), seven labels on the namespace, and three fields in the 11 Deployments: no token, the seccomp profile, and requests and limits.
- **Resilience** (A to C, the same as B to D): 11 objects (10 PDBs and the circuit breaker), and in the 10 Deployments without state, the two replicas, the spread over the nodes, the pause before stopping and the startup probe; the initial delays of the other probes go away in the three that had them.
- **The mesh** (A0 to A): one label on the namespace and the deadline of the catalog. **The circuit breaker** (C′ to C): one object.

Each factor adds the same in both pairs that differ by it, so their effects can be read in a 2×2 design: nothing of one factor changes what the other writes.

**Each overlay creates its namespace (decided).** Its labels come from the components: the injection of the proxy from `mesh`, Pod Security Admission and Kyverno's selector from `security`. Three consequences, measured:

- **`kubectl delete -k` deletes the namespace, and everything in it:** the watch, load and e2e pods applied apart too, in 15.8 s. That is what the campaign wants between runs (Redis starts empty). Applying again while the namespace is being deleted is refused, object by object (`unable to create new content in namespace boutique-a because it is being terminated`): wait until it is gone.
- **A server dry run of a new scenario fails for every object** (`namespaces "boutique-a" not found`, 34 times): a dry run stores nothing, not even the namespace. And a namespace created without its labels would leave Kyverno out of the dry run, since it only looks at namespaces labeled `security=on`. So, the first time, the namespace alone first, with its labels (`kubectl apply -k <overlay> -l kubernetes.io/metadata.name`, the one object that carries that label), then the dry runs, then the apply.
- **A label set by hand on the namespace goes away with the next apply:** removing `security=on` for a moment and applying the overlay put it back before the Deployments, and Kyverno refused them.

**The base, without requests and limits.** It renders the shop deployed by hand without the requests and limits of its 11 containers, which went to the security component with the same values (checked without a cluster, object by object): in A and C the apps have none, so that a noisy neighbor can take their CPU. The Istio proxy brings its own, the same in the four.

**What isn't in any overlay: Kyverno's policies.** They are cluster-wide and act on the namespaces labeled `security=on`; they are installed once, not with an overlay.

## How it fails

| Event | What happened | Why |
|---|---|---|
| The deadline of the catalog with the full name of the Service of another namespace (fault 28) | Neither Kustomize, nor the API server, nor `istiod` complained; the catalog of the scenario was left with no deadline: 5 s per failed page instead of 1 | The namespace of the overlay doesn't reach a name inside a field |
| `adservice` left out of the requests and limits (fault 29) | Kyverno refused its Deployment at the dry run; created from scratch, the scenario came up without it: pages with no ads, the e2e Job failed one check | Kyverno checks the template of a Deployment, which the `LimitRange` doesn't fill: it only fills pods |
| Two replicas for every Deployment, by kind (fault 30) | Two Redis, each with its own carts; the e2e Job failed in 3 of 5 runs | Nothing in Kubernetes knows that `redis-cart` keeps state |
| A field that leaves git, on an object written by `kubectl replace` (fault 31) | `kubectl diff` showed nothing, `kubectl apply` left the field, with a warning | Client-side apply only removes what a previous apply put there |

Four lessons come out of it, on top of those of the base ([Kustomize note](kustomize.md)):

1. **The namespace only reaches the namespace.** A name inside a rule stays as written: short names, and a check in CI that no rule names a namespace (fault 28).
2. **A Deployment carries its own requests and limits.** The `LimitRange` fills in what a bare pod lacks, not a Deployment; Kyverno refuses the Deployment instead of letting the defaults in. In A and C, without Kyverno or a `LimitRange`, nothing notices anyway (fault 29).
3. **The rule of the targets, revised with what was measured:** a target by kind alone only for what every Deployment needs (the pod side of security); what goes to all but one says its exception in the target (`labelSelector: app!=redis-cart`), and CI checks both sides: the ten with two replicas, `redis-cart` with one (fault 30).
4. **Only `kubectl apply` writes the scenarios.** A namespace written by `replace`, `edit` or `set` keeps fields that git no longer has, and no diff shows them: to bring it back to git, `kubectl delete -k` and apply again (fault 31).

## The validation in kind

Each overlay went in the same way: the namespace alone, a bare pod and the overlay in a server dry run, the apply, the e2e Job, and the watch and the load meanwhile. Two scenarios at a time (B and C, then A and D, then A0 and C′, then C again), next to the shop deployed by hand.

- **Every scenario came up:** 11 pods in A and B, 21 in C, D and C′, each with its proxy (`2/2`), and 11 without one in A0. The e2e Job passed its 78 checks in the six.
- **The admission, step by step.** A bare pod in the new namespace of B or D, before the `LimitRange` existed, was refused by Kyverno (no requests or limits), once the proxy was injected and Pod Security had let it through. With the `LimitRange`, the same pod got its defaults and was admitted. In A, C and C′ it got the proxy and nothing else; in A0, nothing.
- **The `LimitRange` and the quota** ([`kind/lab/over-limits.yaml`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/lab/over-limits.yaml)): in B and D, a container that may use 2 CPU was refused with a 403 (forbidden: at most 1 CPU per container), and a pod of four containers of 1 CPU too (the quota: 4.02 CPU asked, 1.78 used of 5 in B). In A and C both went in.
- **Lateral movement.** In B and D, the intruder with the proxy got its connection to `redis-cart` reset after 1 s, and the one without it no answer at all; in A and C both read the carts. The impostor, with the label and the ServiceAccount of `cartservice`, read them in B and D too, as documented ([mesh with security](mesh-security.md)).
- **A kill of the catalog,** forced, as in E2 (the experiment that kills a pod while a user is watching): with one replica, the user saw 503 (service unavailable) for 3.7 s in A, 3.2 s in B and 2.3 s in A0, without the proxy to start; with two, nothing in C and C′, and in D one page of the load waited 1 s on the dead replica and failed. The new pod was ready 3-4 s after the kill with the mesh, 1 s without it.
- **C against C′,** with one replica of the catalog dropping its packets for 30 s: C ejected it, and 12 pages failed; in C′ the proxy kept both replicas as healthy and 146 pages failed, while Kubernetes still had the bad one ready. The only difference between the two overlays is that object.

**Memory.** With two scenarios and the shop by hand, each worker held 1.6-2.3 GiB and the control plane ~2 GiB, and the host of 13.6 GiB had 3.6-3.8 GiB free: the four at once don't fit. Two at a time, or the ones not measured scaled to 0, as the campaign will do.

**Node pools: with Prometheus, not now (decided).** Their purpose is to keep the tools of measurement (Prometheus, Argo CD, Chaos Mesh, k6) off the nodes of the shop, and none of them is in kind yet; the shop deployed by hand, the state the cluster rests in, has no toleration for a tainted pool; and a fourth worker costs ~0.5 GiB more that this block didn't need. The cluster is recreated with four workers (`sistema`, `carga` and two of `app`) in the block of Prometheus and Grafana, and the overlays get then, in one place common to the six, the toleration and the affinity of `app`. Done in that block: the base, for the six ([observability note](observability.md#the-node-pools)).

## How it is measured

- **What each overlay holds, and what each factor adds:** [`check_render.py`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kustomize/tests/check_render.py), which went on 2026-12-22 for a list of seven lines in `ci/checks.py`, without a cluster: `kubectl kustomize`, then `kubectl label --local -o json` (which turns the YAML into JSON), the name of each namespace replaced, and the leaves of each object compared one by one.
- **What the API server would refuse:** `kubectl diff -k` and `kubectl apply --dry-run=server -k`, once the namespace exists; for a bare pod, `kubectl apply --dry-run=server -f <pod> -o json`, which shows the pod as admitted, proxy and defaults included.
- **What the proxy does:** the timeout of each route in its `config_dump`; the replicas it ejected (`health_flags`) and its counters (`ejections_enforced_total`, `upstream_rq_timeout`), as in the [mesh note](mesh.md).
- **What the user saw:** the watch pod; the pages that failed, the error lines of `frontend` (with `-l` and `--tail=-1`: with a selector, `kubectl logs` keeps only the last 10 lines of each pod).
- **Memory:** `docker stats` of each node, and `free` on the host.

## What it means for the experiment

**Decided:**

- **The layout** (decided): the base, three components (`mesh`, the same in the four scenarios; `security`; `resilience`), and six overlays: A to D, and A0 and C′, which the pilot needs and cost two files each. The files of `kind/lab/` that are whole objects of a factor moved into its component, the only copy: by hand, the same files with `-n boutique`. The patches by hand stay in `kind/lab/`, since `kubectl patch` and Kustomize need them in different shapes.
- **Each overlay creates its namespace** (decided), with the order of a new scenario: the namespace alone, the dry runs, the apply; `kubectl delete -k` between runs.
- **The base without requests and limits, and the security component with the values of each service** (decided; sized again at the rate of the campaign).
- **A startup probe for the ten services** (decided), not only the four that had one in the lab: three of the other six (email, payment, recommendation) took 11 s to be ready after a restart of the cluster, for the same first failed check.
- **The rule of the targets, revised** (decided): by kind alone only for what every Deployment needs; the exception named in the target for what goes to all but one; CI checks both sides.
- **Short names inside every rule** (decided), checked by CI, like the images (only kind's for now) and each factor's reach.
- **The LimitRange's defaults, measured:** at 20 and 50 page loads a second `adservice` ran with them (68-79 MiB of 128, throttled in 6-8 % of the periods, no ad lost), which corrects the earlier assumption that its JVM needs more. They are no plan anyway: a Deployment never gets them, Kyverno refuses it first, and each service carries its own values (decided).
- **Two scenarios at a time in kind** (decided), and the pools with Prometheus (decided).

**Pending, on what doesn't exist yet:**

- **The requests, limits and quota of the campaign,** from what each service uses at the rate calibrated in AKS.
- ~~The pools in kind~~ and the toleration and affinity of the overlays: done in the block of Prometheus and Grafana ([observability note](observability.md#the-node-pools)).
- **The component of images** (Task 10, done): the check of the images changed with it, from `boutique/<service>:local` to the registry of GitHub by digest, in kind and in AKS.
- **Argo CD** (Task 13, done): an `ApplicationSet` over these overlays, which deploys one when it is asked to. It doesn't bring back a field that only `kubectl replace` wrote (faults 31 and 43; [argocd.md](argocd.md)).
- **The fields and the bad practices of the overlays,** with their Istio objects: done later, in the CI ([ci-platform.md](ci-platform.md)), instead of Kubevious, which only saw the base.
