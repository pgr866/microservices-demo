# Kustomize: the scenarios

*[Español](README.es.md)*

[Kustomize](https://kustomize.io/) builds the YAML of each scenario from normal YAML files and a list of changes over them (adding, removing or modifying fields), without templates with blanks to fill in. It comes inside `kubectl`.

## How it works

- **Base** ([`base/`](base/kustomization.yaml)): what all the scenarios have in common, the 10 services and Redis.
- **Component** ([`components/`](components)): a reusable piece that several scenarios include: objects to add and patches to apply. It can't be built on its own.
- **Overlay** ([`overlays/`](overlays)): the folder that builds a scenario. It takes the base, its list of components and its namespace, which it creates itself.
- **Patch:** changes objects that already exist, and its **target** says which ones (by kind, name or labels).
- **Render:** the final YAML. `kubectl kustomize <folder>` shows it, and `kubectl apply -k <folder>` applies it.

**The order of assembly:** first the `resources` (the base and the namespace), then each component in the order of the list, and last the patches of the overlay. A component only sees what came before it: that is why C′ deletes the circuit breaker in the patch of its overlay, which goes last.

## The scenarios

**Only the list of components changes.** Each factor adds exactly the same in its two pairs (from A to B the same as from C to D); if not, the comparison wouldn't measure only the factor. Security and resilience touch different fields, so D comes out the same in any order.

| Overlay | Namespace | `mesh` | `chaos` | `security` | `resilience` |
|---|---|---|---|---|---|
| [`a`](overlays/a/kustomization.yaml), the base | `boutique-a` | yes | yes | | |
| [`b`](overlays/b/kustomization.yaml), security | `boutique-b` | yes | yes | **yes** | |
| [`c`](overlays/c/kustomization.yaml), resilience | `boutique-c` | yes | yes | | **yes** |
| [`d`](overlays/d/kustomization.yaml), both | `boutique-d` | yes | yes | **yes** | **yes** |
| [`a0`](overlays/a0/kustomization.yaml), A without the mesh (only E1) | `boutique-a0` | | | | |
| [`c-prime`](overlays/c-prime/kustomization.yaml), C without the circuit breaker (only E2b) | `boutique-c-prime` | yes | yes | | yes, with the circuit breaker deleted |

And two that are never measured:

- [`production`](overlays/production/kustomization.yaml): every measure in use at once. D without `chaos`, with the [public entrance](../entrance/README.md), the [autoscaler](../argocd/README.md#the-autoscaler) and a circuit breaker in each service ([ADR 0040](../docs/adr/0040-production-is-a-scenario-of-its-own.md)).
- [`staging`](overlays/staging/kustomization.yaml): B without `chaos` and with the new images of the CD, to try them before deploying them. As soon as it is healthy, Argo CD launches the tests of the shop inside it ([`e2e/`](../e2e/README.md)). Each app reserves only 10m, to fit next to production ([ADR 0030](../docs/adr/0030-the-staging-and-the-way-into-the-cluster.md)).

### The components

| Component | What it adds |
|---|---|
| [`images-ghcr`](components/images-ghcr/kustomization.yaml) | The images signed by the CD, by digest, the same in kind and in AKS; that of Redis is the copy that the CD keeps ([`ci/mirrors.txt`](../ci/mirrors.txt)). The base includes it, so no scenario can have another version. Only the pull request of the CD changes it |
| [`mesh`](components/mesh/kustomization.yaml) | The label with which Istio puts its proxy in each pod, and the deadline of 1 s for each call to the catalog ([Istio](../values/README.md#istio-the-mesh)) |
| [`chaos`](components/chaos/kustomization.yaml) | The annotation that opens the namespace to Chaos Mesh. It changes nothing else |
| [`security`](components/security/README.md) | The security factor |
| [`resilience`](components/resilience/README.md) | The resilience factor |

The policies of Kyverno go in no scenario: they are for the whole cluster and are installed once ([`policies/`](policies/README.md)).

## What the base holds

Each service has three objects in its file: Deployment, Service and ServiceAccount. What the 11 pods share is written only once, in [`every-pod.yaml`](base/every-pod.yaml).

- **Pod:** the smallest unit, one or more containers with a shared IP. It is ephemeral: if it is deleted, another one is created with another IP; if only its container dies, it is restarted in the same pod.
- **Deployment:** declares how many replicas and with which template. It creates a **ReplicaSet** for each version, which keeps those replicas alive: if a pod dies, it creates another at once.
- **Rollout:** when the template changes, a new ReplicaSet opens replicas while the old one closes them. With 1 replica, the old one doesn't stop until the new one is ready.
- **Service:** the fixed IP and name with which the service is called ([how](../values/README.md#cilium-the-network)).
- **ServiceAccount:** the identity of the pod. Each service has its own, to tell it apart in its certificate of the mesh and in the rules of who calls whom.
- **Probes:** the check that the kubelet does every 10 s, the health call of gRPC (in `frontend`, `/_healthz`; in Redis, a connection). After 3 failures in a row:
  - the **readiness** probe takes the pod out of its Service: it stops getting traffic without a restart, and comes back if it recovers;
  - the **liveness** probe restarts the container inside the same pod.
  - `cartservice` and `adservice` have 3 s to answer instead of 1, because .NET and Java start slowly (fault 2).
- **Least privileges, in every scenario:** no root (`runAsNonRoot`), no way to escalate (`allowPrivilegeEscalation: false`), no Linux capabilities (`drop: [ALL]`) and a read-only file system.
- **The `app` pool:** the `nodeSelector` and the toleration that keep the shop on its nodes ([why both](../kind/README.md#how-the-node-of-a-pod-is-chosen)).
- **Without requests or limits,** which belong to the security factor. Without that, the experiment of the noisy neighbor would make no sense.
- **Redis** keeps the carts in memory, with a cap of 200 MB, under the limit of its container: when it fills up it drops those that have gone unused the longest, instead of being killed by the kernel. They expire after 48 h.

## See it before applying it

```sh
kubectl kustomize kustomize/overlays/d                          # what it generates; the cluster isn't involved
kubectl apply --dry-run=server -k kustomize/overlays/d          # whether the API server would accept it, without applying it
kubectl diff -k kustomize/overlays/d                            # what would change in the cluster, field by field
```

The last two need the namespace to exist. In a scenario that Argo CD deployed, `diff` always shows its annotation (`argocd.argoproj.io/tracking-id`), which isn't in git: that isn't a change.

**What sets two scenarios apart,** which is the best way to see a whole factor (here, the resilience one):

```sh
diff <(kubectl kustomize kustomize/overlays/a) <(kubectl kustomize kustomize/overlays/c)
```

## Deploy it

Argo CD does it when `scenario.py` asks it to, from scratch and with what is in `main` ([more](../argocd/README.md#a-scenario)):

```sh
python3 argocd/scenario.py up boutique-d
kubectl get all -n boutique-d                                   # what there is
kubectl port-forward -n boutique-d svc/frontend 8082:80         # the shop, at http://localhost:8082
python3 argocd/scenario.py down boutique-d
```

Without Argo CD, the base alone, without any factor. Each overlay sets its namespace, but the base doesn't: `-n` chooses it.

```sh
kubectl create namespace boutique
kubectl apply -k kustomize/base -n boutique
kubectl delete namespace boutique
```

**What is changed by hand isn't always undone.** `kubectl apply` only controls the fields that the YAML writes: one changed with `edit`, `set` or `replace` that git doesn't write stays in the cluster, and neither does `diff` show it nor does Argo CD stop saying `Synced` (faults 31 and 43). To go back to what git says, delete the scenario and deploy it again.

## Silent traps

- **A change that doesn't find its object does nothing, and doesn't say so:** an image or a `target` misspelled. The only clue is an empty `diff`. That is why each patch names its object inside: that way, if it doesn't exist, it fails (faults 25 and 26).
- **A container misspelled in a patch adds another container,** without an image, because Kustomize joins them by name. This one the API server does refuse.
- **A patch for «every Deployment» also reaches Redis:** with 2 replicas there would be two Redis with different carts. That is why the one of the replicas leaves it out with `labelSelector: app!=redis-cart` (fault 30).
- **Short names in the rules of Istio:** `namespace:` sets the namespace of each object, but doesn't change the names written inside. With a full name, the rule of every scenario would point at a single one. With the short one (`productcatalogservice`), the same file works in all of them (faults 24 and 28). The only exception is the circuit breakers of production, which are for every service of its namespace.
- **No extra label in the selectors:** it isn't needed, because the namespace already tells the scenarios apart. And `kubectl apply` isn't all or nothing: the API server refuses the Deployments, but does change the Services, and the shop goes down (faults 25 to 27).

As Kustomize doesn't warn, the CI looks at it without a cluster: a short list in [`ci/check.sh`](../ci/check.sh) (`holds`) says what each scenario has to have, and that no other has it. The rest is looked at by the schemas, `kube-linter` and Kyverno ([`ci/`](../ci/README.md#the-checks-of-the-platform)). A wrong port in a NetworkPolicy can only be seen in a cluster.

## A new scenario

1. A folder in `overlays/`, which creates its namespace, with the labels that its components give it. When the scenario is deleted, everything inside goes with it, also the test pods created by hand.
2. What it has to have, in the lists `holds` of [`ci/check.sh`](../ci/check.sh).
3. A line in the list of Argo CD ([`scenarios.yaml`](../argocd/scenarios/templates/scenarios.yaml)).

The faults mentioned here, with their number, are in the [catalog](../docs/fault-catalog.md); the tests, in the notes of [Kustomize](../docs/notes/kustomize.md) and of [the scenarios](../docs/notes/scenarios.md).
