# Kustomize: the common base

The first block of Task 8: the base that the four scenarios share, built with Kustomize from the manifests deployed by hand in Task 4. What Kustomize does with a base, how to see what it generates before applying it, and what it gets wrong without a word; what was left of upstream's `kustomize/`; and the limit of gRPC streams, measured with the mesh. Everything was done with `kubectl` on the kind cluster, with the watch pod and the load of [`kind/load/`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#load-the-shop) in the background. The components of the two factors, what the mesh adds in the four scenarios and the overlays A to D come in the next branch. The faults provoked are in the [fault catalog](../fault-catalog.md) (25 to 27, and an addition to 5); the commands, in [`kind/README.md`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#the-base-with-kustomize) and [`kustomize/README.md`](../../kustomize/README.md). This note keeps the model, the measurements and what they mean for the experiment.

## What it is

**A base and layers on top, all plain YAML.** Kustomize takes a directory with a `kustomization.yaml`, reads the files it lists, changes them as it says and prints the result. There are no templates and no variables: a layer can only add objects and change fields of the ones it takes. Compose's override files work the same way, merging a second file over the first. `kubectl kustomize <dir>` prints the result, and `-k <dir>` takes it in `apply`, `diff` and `delete`.

| Field | What it does | In this repo |
|---|---|---|
| `resources` | The files, or other kustomizations, to take | The 10 files of the base; an overlay will take the base |
| `images` | Changes the name, tag or digest of every container whose image has the name given | The tag of the 10 images of the shop, in the base |
| `patches` | Changes fields of objects: a piece of the object, merged by name (strategic merge), or a list of operations on paths (JSON 6902), with an optional `target` that picks the objects | Not in the base; the factors will be patches |
| `namespace` | Sets the namespace of every object | Not in the base (`-n` chooses); each overlay will set its own |
| `labels` | Adds labels to every object, and also to the selectors and pod templates only if told | `kind/watch` and `kind/load`, on the objects only |
| `configMapGenerator` | Makes a ConfigMap from files, with a hash of its content at the end of the name, and rewrites the references to it | The scripts of `e2e/`, `kind/watch` and `kind/load` |
| `components` | Takes a component: a reusable set of changes, applied to whatever the kustomization that takes it has | `mesh`, `chaos`, `entrance` and the two factors |

**Generators make a change of content a change of name.** `kind/watch` names its ConfigMap `watch-script-kg5b6mmdk8`; with one more line in the script, `watch-script-fkhfh8m8b8`, and the reference in the pod changes with it. A Deployment that uses it rolls out on its own when the script changes, which a plain ConfigMap wouldn't do; a pod or a Job, whose spec can't change, has to be deleted first. The old ConfigMap stays until it is deleted.

**Seeing before applying: three steps, each one asks more.**

| Command | Who answers | What it catches |
|---|---|---|
| `kubectl kustomize <dir>` | Kustomize, on its own | A file or a patch that names an object that doesn't exist; malformed YAML |
| `kubectl diff -k <dir> -n <ns>` | The API server, without storing anything | The fields that would change, object by object; what validation and admission would refuse |
| `kubectl apply --dry-run=server -k <dir> -n <ns>` | The API server, without storing anything | The same refusals, and the objects that would go through |

None of them catches a change that matches nothing: that only shows as a diff with nothing where something was expected.

## The base

**Rebuilt from the manifests deployed by hand.** Upstream's base and the plain manifests of Task 4 had the same structure; what set them apart was the cleanup of Task 4 (images, the load generator, variables no one reads, the port of `emailservice`, the 5 s of grace, the margin of two probes). The base took those files and generated, object by object, what they held: `kubectl diff -k kustomize/base -n boutique` printed nothing against the shop deployed by hand. The plain manifests, a second copy of the same, were deleted in the end. Two things went into both: `redis-cart` without snapshots and with a memory cap of its own (fault 5), and `REQUEST_TIMEOUT=5s` written in `frontend`, the same as its default, so that it can't change without a change in git.

**In its own namespace, next to the shop deployed by hand,** the base came up with the 11 pods ready, the e2e Job passed its 78 checks, and the load of 20 page loads a second ran with a median of 10 ms.

**The image of each service, in one place.** The manifests of the base only name each image (`boutique/<service>`), and one `images` block of the base gives the tag for the four scenarios: `local`, the images that `kind/load-images.sh` loads into the nodes, never pulled. A single place means the four can't run different versions, and that a name is typed once. In AKS, one component points the same names at ACR by digest. Since the second block of Task 10, the scenarios run the images of the registry, which the CD signs: a component that Argo CD adds to each one ([cd.md](cd.md#the-images-of-the-registry-in-the-scenarios)).

**Upstream's `kustomize/`, gone.** `non-public-frontend` stayed for a while: the six overlays took it to delete `frontend-external`, the Service of type `LoadBalancer` that gives `frontend` a public IP by plain HTTP (fault 43). In the end it went with that Service, from the base and the shop by hand, since nothing used it: in kind it never gets an address, the shop by hand is opened with `port-forward`, and the only way in from outside is the public entrance (Task 10). The rest went earlier: the components for Google Cloud, upstream's NetworkPolicies and Istio resources (the factors replace them, from [`kind/lab/`](https://github.com/pgr866/microservices-demo/tree/e6da8edb/kind/lab)), its images with placeholders, branding, shared session, base URL and load generator, its tests, and the part of the Terraform of GCP that edited one of them.

## How it fails

| Event | What happened | Why |
|---|---|---|
| An `images` entry with the name of the service, not of the image | No error anywhere; `frontend` kept its image | An entry that matches no image changes nothing |
| A patch with the name of the container misspelled | Kustomize added a container with no image; the API server refused the Deployment, at `kubectl diff` already | Containers merge by name: a new name is a new container |
| A patch whose `target` matches nothing | No error anywhere; nothing changed | A `target` that picks no object is not an error; a name inside the patch is |
| A label added also to the selectors, over a running shop | The 11 Deployments refused, the 12 Services changed: 504 from 2 s after, then no answer, until the base went back on, and 7.2 s more | A Deployment's selector can't change, a Service's can, and `kubectl apply` goes on object by object |

Three lessons come out of it:

1. **What matches nothing is silent.** Kustomize reports an object it can't find by name, but not a selection that picks nothing. The defense is to name objects where a mistake fails, and to check in the render that each change reached what it should (faults 25 and 26).
2. **An apply is not a transaction.** Each object goes on its own, so a refused change can leave the objects around it half changed. The server dry run shows both sides before anything moves (fault 27).
3. **A label of the scenario has no business in a selector.** The namespace already tells the scenarios apart.

## The limit of gRPC streams, with the mesh

Without the mesh, with Redis frozen for 60 s at 50 page loads a second, `cartservice` refused 100 calls with `ENHANCE_YOUR_CALM` and then closed `frontend`'s connection: 100 pages with 429 (too many requests, for something the user didn't do) and 100 with 503 (service unavailable). Kestrel allows 100 calls open on a connection, and `frontend`'s client opens a new call as soon as it gives up on one, while the handler of the one it gave up on still waits for Redis. With the mesh, none: `frontend` talks to its own proxy, which sets no such limit, and the proxy of `cartservice` opened two more connections to Kestrel instead of overfilling one. The rest was the same with and without the mesh: 504 (gateway timeout) for the first ~22 s, 503 at once after, 200 in the same second Redis came back (fault 5).

With the mesh, 48 of the ~670 pages that ran out of time came back as 503 instead of 504: `frontend`'s proxy enforces the same deadline and, when it gives up first, reports the service as unavailable.

## How it is measured

- **What Kustomize generates:** `kubectl kustomize`, and for two trees that should match, each object converted to JSON with sorted keys and compared one by one; against a namespace, `kubectl diff -k`.
- **What the API server would refuse, and what it would take:** `kubectl apply --dry-run=server -k`.
- **What a mistake cost the user:** the watch pod, with the load in the background; a Service with no pods behind it in its EndpointSlice.
- **Kestrel's guard:** the errors `frontend` logged, by gRPC code (`ResourceExhausted` with `ENHANCE_YOUR_CALM`, `Unavailable` with `connection reset by peer`); with the mesh, the counters of the proxy of `cartservice` towards Kestrel (`upstream_cx_total`, `http2.rx_reset`, `goaway`), which Istio doesn't keep by default.

## What it means for the experiment

**Decided:**

- **The base holds what is equal in A, B, C and D, and renders the shop deployed by hand** (decided). The requests and limits stay in it for now, to move to the security component in the next branch.
- **The image of each service in one place per environment** (decided): the `images` block of the base in kind; over each scenario, in kind and in AKS, one component of images from the registry of GitHub by digest, which Argo CD adds and only the pull request of the CD updates (Task 10, ADR 0027 and 0028). The overlays never set images. `redis-cart`'s image stays pinned by digest in its file, like in `compose.yaml`, so that Renovate updates the two together.
- **Rules for the overlays** (decided): no label in a selector; each patch names its object inside the patch, and one for every Deployment uses a `target` by kind alone; `kubectl diff -k` and a server dry run before applying; and CI checks the render of each overlay, not only that it builds: that each component reached all its objects and that each image is the expected one (Task 6).
- **No limit of gRPC streams is touched** (decided). The mesh, in the four scenarios, keeps Kestrel's guard and the queue on `frontend`'s single connection out of the way; variant A0, without it, only runs the performance test, with no failures and a handful of calls open at a time.
- **In the analysis, 503 and 504 count together as failed pages** (decided): with the mesh, which of the two a page gets when it runs out of time depends on whether `frontend` or its proxy gave up first.

**Pending, on what doesn't exist yet:**

- **Task 8, next branch:** the components of the two factors and of the mesh, the four overlays, and their validation in kind.
- **Task 10:** the component of images for AKS, and Kyverno's policy of images by digest without the exception for kind's `boutique/*`.
- **Task 13 (done):** Argo CD adds that component to each scenario, in the template of its ApplicationSet ([argocd.md](argocd.md)).
- **Task 6:** the checks of the render of each overlay, once the components exist.
