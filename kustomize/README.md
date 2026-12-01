# Kustomize

[Kustomize](https://kustomize.io/) builds the manifests of each scenario of the experiment from a common base, without templates: every layer is plain YAML, and a `kustomization.yaml` says which files to take and what to change in them. It is built into `kubectl` (`kubectl kustomize`, and `-k` in `apply`, `diff` and `delete`).

## Layout

| Path | What it holds |
|---|---|
| [`base/`](base/kustomization.yaml) | What the four scenarios have in common: the 10 services and `redis-cart`, each with its Deployment, Service and ServiceAccount. It renders exactly the manifests of [`kubernetes-manifests/`](../kubernetes-manifests/README.md). |
| [`components/non-public-frontend`](components/non-public-frontend/README.md) | Deletes `frontend-external`, the public entry outside the Gateway. |
| [`tests/`](tests/README.md) | Combinations of the base and the components that CI renders. |
| [`kustomization.yaml`](kustomization.yaml) | The base on its own, for CI. |

Still to come (Task 8): the components of the two factors (`security` and `resilience`) and what the mesh adds in the four scenarios, and one overlay per scenario, a layer that takes the base and those components and sets its namespace (`boutique-a` to `boutique-d`). Upstream's components for Google Cloud, its NetworkPolicies and Istio resources, and its load generator are gone: the factors replace the last ones, from [`kind/lab/`](../kind/lab).

## See it before applying it

```sh
kubectl kustomize kustomize/base                          # what it generates; the cluster isn't involved
kubectl diff -k kustomize/base -n boutique                # what would change in a namespace, field by field
kubectl apply --dry-run=server -k kustomize/base -n boutique   # what the API server would refuse
kubectl apply -k kustomize/base -n boutique
```

The base sets no namespace, so `-n` chooses where it goes; each overlay will set its own. `kubectl diff` asks the API server what `apply` would do, so it also shows what admission would refuse, and prints nothing when the namespace already holds exactly what the base generates. Against the shop deployed by hand from `kubernetes-manifests/`, it shows nothing.

Kustomize says nothing about a change that matches nothing: an `images` entry with a name no container has, or a patch whose `target` picks no object, generate the base unchanged, and the API server has nothing to refuse. A patch that names its object inside it fails the render when that object doesn't exist. And `kubectl apply` is not a transaction: a label added to the selectors gets every Deployment refused and every Service changed, and the shop goes down. Hence the rules for the overlays: no label in a selector, each patch naming its object (or, for every Deployment, a `target` by kind alone), a diff and a server dry run before applying, and CI checking that the render holds each change ([`docs/notas/kustomize.md`](../docs/notas/kustomize.md), faults 25 to 27 of the [fault catalog](../docs/fault-catalog.md); the labs, in [`kind/lab/kustomize/`](../kind/README.md#what-kustomize-doesnt-say)).

## Images

The image of each of the 10 services is set in one place, the `images` block of [`base/kustomization.yaml`](base/kustomization.yaml), so that the four scenarios can't run different versions; the manifests of the base only name each image (`boutique/<service>`). In kind it is the image built by [`kind/load-images.sh`](../kind/load-images.sh), tag `local`, never pulled. In AKS (Task 10), the deployment adds on top of each scenario a component that points the same names at ACR by digest and lets the nodes pull them; the CD pipeline only updates that component, and the overlays never set images. `redis-cart`'s image comes from Docker Hub, pinned by digest in [`base/cartservice.yaml`](base/cartservice.yaml) as in `compose.yaml` and `kubernetes-manifests/`, so that Renovate updates the three together.

## CI

- [kustomize-build-ci](../.github/workflows/kustomize-build-ci.yaml) renders `kustomize/` and each directory of `tests/`.
- [kubevious-manifests-ci](../.github/workflows/kubevious-manifests-ci.yaml) validates what `kustomize/` renders.
