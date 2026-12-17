# Kustomize

[Kustomize](https://kustomize.io/) builds the manifests of each scenario of the experiment from a common base, without templates: every layer is plain YAML, and a `kustomization.yaml` says which files to take and what to change in them. It is built into `kubectl` (`kubectl kustomize`, and `-k` in `apply`, `diff` and `delete`).

## Layout

| Path | What it holds |
|---|---|
| [`base/`](base/kustomization.yaml) | What the four scenarios have in common: the 10 services and `redis-cart`, each with its Deployment, Service and ServiceAccount, every pod in the `app` node pool ([`base/app-pool.yaml`](base/app-pool.yaml)). It renders the manifests of [`kubernetes-manifests/`](../kubernetes-manifests/README.md) without their requests and limits, which belong to the security factor. |
| [`components/mesh`](components/mesh/kustomization.yaml) | What the mesh adds in the four scenarios: the Istio proxy in every pod of the namespace, and a deadline of 1 s per call to the catalog. |
| [`components/chaos`](components/chaos/kustomization.yaml) | What lets Chaos Mesh provoke a fault in the scenario (E2, E2b): an annotation on its namespace, the same in the four and C′. It changes nothing else. |
| [`components/security`](components/security/kustomization.yaml) | The security factor (B and D): the labels of Pod Security Admission and Kyverno on the namespace, the requests and limits of each service, seccomp and no token, the NetworkPolicies, a `LimitRange` and a quota, mTLS `STRICT` and who may call each service. |
| [`components/resilience`](components/resilience/kustomization.yaml) | The resilience factor (C and D): two replicas of the ten services that keep no state, spread over the nodes, with a pause before stopping and a startup probe; a PDB for each; the circuit breaker of the catalog. |
| [`components/entrance`](components/entrance/kustomization.yaml) | Lets the public entrance ([`entrance/`](../entrance/README.md)), in its own namespace, reach the `frontend` of the scenario: a `ReferenceGrant`, with no pod and no traffic of its own. |
| [`policies/`](policies/kustomization.yaml) | What the security factor installs once for the whole cluster, with Kyverno: its three policies, which act on the namespaces that `components/security` labels. |
| [`overlays/`](overlays) | One per scenario, each in a namespace it creates: `a`, `b`, `c` and `d`, and the variants `a0` (A without the mesh, for the performance test) and `c-prime` (C without the circuit breaker, for the gray failure). And `staging`, the staging of the CD, which is never measured. |
| [`tests/`](tests/README.md) | The check of what each overlay renders. |
| [`kustomization.yaml`](kustomization.yaml) | The base on its own, for CI. |

Every scenario also has `entrance`:

| Overlay | Namespace | Components |
|---|---|---|
| [`a`](overlays/a/kustomization.yaml) | `boutique-a` | mesh, chaos |
| [`b`](overlays/b/kustomization.yaml) | `boutique-b` | mesh, chaos, security |
| [`c`](overlays/c/kustomization.yaml) | `boutique-c` | mesh, chaos, resilience |
| [`d`](overlays/d/kustomization.yaml) | `boutique-d` | mesh, chaos, security, resilience |
| [`a0`](overlays/a0/kustomization.yaml) | `boutique-a0` | none |
| [`c-prime`](overlays/c-prime/kustomization.yaml) | `boutique-c-prime` | mesh, chaos, resilience, without the circuit breaker |

**The staging of the CD** ([`staging`](overlays/staging/kustomization.yaml), in `boutique-staging`) is B without `chaos` nor `entrance`, and with the test of the shop ([`e2e/`](../e2e/README.md)) as a hook of Argo CD: a Job that it runs once everything is synced and healthy, and whose end is that of the sync ([ADR 0030](../docs/adr/0030-the-staging-and-the-way-into-the-cluster.md)). B and not D: next to C, which plays production, D doesn't fit in the two machines of the shop. CI checks that it is B and nothing else.

What holds for the whole mesh (no retries, 1 s to open a connection, the proxy's image and resources) is in the values of `istiod` ([`kind/istiod-values.yaml`](../kind/istiod-values.yaml)), not here; Kyverno's policies are cluster-wide and installed once ([`policies/`](policies/kyverno-policies.yaml)).

## How the pieces compose

A **component** is a reusable set of changes, objects to add and patches to apply, that an overlay takes; it can't be built on its own. An **overlay** takes the base, creates its namespace and lists its components. Kustomize gathers the `resources` first (the base and the namespace), then applies each component in the order listed, each one to everything gathered so far, and last the overlay's own fields: its patches and its namespace. A component only sees what came before it: a patch that deletes the circuit breaker fails in a component listed before `resilience`, and works in the overlay of C′. The two factors touch different fields, so their order doesn't change the render.

`namespace:` sets the namespace of every object, and renames a Namespace object to it, but never changes a name written inside a field: the host of a VirtualService, the caller of an `AuthorizationPolicy`, the namespace a NetworkPolicy selects. So no file of the components writes the name of a namespace: Istio reads short names (`productcatalogservice`, `serviceAccounts: [frontend]`) in the namespace of the rule, and a full name would point every scenario at one namespace (faults 24 and 28 of the [fault catalog](../docs/fault-catalog.md)).

The rules of the overlays (faults 25 to 31):

- No label in a selector: the namespace already tells the scenarios apart.
- Each patch names its object inside the patch, which fails the render if it doesn't exist. A patch for every Deployment uses a `target` by kind alone, and only if every Deployment needs it (the pod side of security, the `app` pool of the base); one for all but one says the exception in the target, as `labelSelector: app!=redis-cart` for the two replicas.
- No name of a namespace inside an object.
- A server dry run before each apply by hand, and only Argo CD, or `kubectl apply -k`, writes a scenario: both only remove the fields they put there themselves, and a field written by `replace`, `edit` or `set` stays when git no longer has it, with no diff to show it and the application `Synced` (faults 31 and 43). To bring a scenario back to git, delete it and apply it again.
- CI checks what each overlay renders, not only that it builds.

## A new scenario

For a run, Argo CD deploys it: an overlay is one more line in the list of its ApplicationSet ([`argocd/scenarios`](../argocd/scenarios/templates/scenarios.yaml)), and `python3 argocd/scenario.py up boutique-b` brings it up from scratch ([`argocd/README.md`](../argocd/README.md#a-session)). By hand, for a lab, with no session started:

Each overlay creates its namespace, with the labels its components give it. A server dry run stores nothing, not even the namespace, so the first time every object fails with `namespaces "boutique-b" not found`; and a namespace without its labels would leave Kyverno out of the dry run. The namespace goes first, alone (it is the only object with the label `kubernetes.io/metadata.name`):

```sh
kubectl apply -k kustomize/overlays/b -l kubernetes.io/metadata.name   # the namespace, with its labels
kubectl apply -n boutique-b --dry-run=server -l app=intruder -f isolation/e3-intruder.yaml   # a bare pod through the whole admission
kubectl apply --dry-run=server -k kustomize/overlays/b                  # what the API server would refuse
kubectl apply -k kustomize/overlays/b
kubectl delete -k kustomize/overlays/b                                  # the namespace and everything in it
```

`kubectl delete -k` takes the whole namespace, the test pods applied apart too (~16 s); applying again before it is gone is refused (`being terminated`): `kubectl wait --for=delete namespace/boutique-b` first. A label set by hand on the namespace is undone by the next apply. Istio and Kyverno have to be installed first, with Kyverno's policies ([`kind/README.md`](../kind/README.md#the-scenarios)); A0 needs neither.

## See it before applying it

```sh
kubectl kustomize kustomize/overlays/d                          # what it generates; the cluster isn't involved
python3 kustomize/tests/check_render.py                         # what each overlay holds, and what each factor adds
kubectl diff -k kustomize/overlays/d                            # what would change in its namespace, field by field
kubectl apply --dry-run=server -k kustomize/overlays/d          # what the API server would refuse
```

The base sets no namespace, so `-n` chooses where it goes; each overlay sets its own. `kubectl diff` asks the API server what `apply` would do, so it also shows what admission would refuse, and prints nothing when the namespace already holds exactly what the overlay generates. Against the shop deployed by hand from `kubernetes-manifests/` it prints nothing either, but not because they are the same: the base no longer has requests and limits, and the shop by hand, last written by `kubectl replace`, keeps them (fault 31).

Kustomize says nothing about a change that matches nothing, or more than meant: an `images` entry with a name no container has, a patch whose `target` picks no object, or one that picks one too many, as `redis-cart` in a patch of replicas by kind (fault 30). A patch that names its object inside it fails the render when that object doesn't exist. And `kubectl apply` is not a transaction: a label added to the selectors gets every Deployment refused and every Service changed, and the shop goes down (faults 25 to 27; [`docs/notas/kustomize.md`](../docs/notas/kustomize.md), [`docs/notas/scenarios.md`](../docs/notas/scenarios.md); the labs, in [`kind/lab/kustomize/`](../kind/README.md#what-kustomize-doesnt-say)).

## Node pools

The shop runs on the `app` node pool, in kind ([`kind/cluster.yaml`](../kind/cluster.yaml)) and in AKS (Task 7): its nodes carry the label `pool=app` and the taint `pool=app:NoSchedule`, which keeps every other pod off. [`base/app-pool.yaml`](base/app-pool.yaml) gives every Deployment of the base the toleration of that taint, with its value, and a `nodeSelector` on the label: the toleration only lets a pod in, and alone left 2 of 11 pods on the node of the tools (fault 32 of the [fault catalog](../docs/fault-catalog.md)). The same lines are in each file of `kubernetes-manifests/`. The six overlays inherit them; with two replicas, the spread of the resilience factor counts only the two nodes of `app`, one replica on each.

## Images

The image of each of the 10 services is set in one place, the `images` block of [`base/kustomization.yaml`](base/kustomization.yaml), so that the scenarios can't run different versions; the manifests of the base only name each image (`boutique/<service>`). In the base it is the image built by [`kind/load-images.sh`](../kind/load-images.sh), tag `local`, never pulled, as in the shop by hand. **The scenarios run those of the registry:** a component points the same names at the images that the CD signed, by digest, and lets the nodes pull them, and the ApplicationSet of Argo CD adds it to every scenario ([`argocd/README.md`](../argocd/README.md#the-images-of-the-registry)): [`components/images-ghcr`](components/images-ghcr), the same in kind and in AKS, written by [`ci/component.py`](../ci/component.py) after checking each signature, in the pull request of the CD. The overlays never set images. `redis-cart`'s image is pinned by digest in [`base/cartservice.yaml`](base/cartservice.yaml) where it comes from, Docker Hub, as in `compose.yaml` and `kubernetes-manifests/`; the same component points it at the copy that the CD keeps ([`ci/mirrors.toml`](../ci/mirrors.toml)). Rendered alone, an overlay isn't the scenario that runs: in B and D its images would be refused.

## CI

The job `platform` of [`ci.yaml`](../.github/workflows/ci.yaml), in every pull request and without a cluster ([`ci/README.md`](../ci/README.md)):

- **The render:** every folder here, and what each overlay holds ([`tests/check_render.py`](tests/check_render.py)): each component reaches every object it should and no other, every image is the expected one, every port is one where somebody listens, no rule names a namespace inside it, every pod of the shop goes to the `app` pool, and each factor adds exactly the same in both pairs of scenarios that differ by it. It prints what each factor adds, and checks that the base renders the shop by hand of `kubernetes-manifests/` without its requests and limits.
- **The objects:** each field against the schema of its kind, also those of Istio and Kyverno; the bad practices that `kube-linter` finds, which have to be those of [`ci/kube-linter.toml`](../ci/kube-linter.toml); and the policies of [`policies/`](policies) over each scenario.
