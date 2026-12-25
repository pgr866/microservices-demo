# Security

The sixth block of Task 4: who may call the API server and with what (RBAC and the token of each pod), Pod Security Admission, Kyverno, the security factor by hand, and what it adds to the recovery of a killed pod. Everything was done by hand with `kubectl` on the kind cluster, with the watch pod and 20 page loads a second in the background ([`kind/load/`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#load-the-shop)), using the files of [`kind/lab/`](https://github.com/pgr866/microservices-demo/tree/e6da8edb/kind/lab). The parts of the security factor that belong to the mesh (mTLS `STRICT`, `AuthorizationPolicy`, `istio-cni`) come in the mesh block, and `verifyImages` in week 8. The faults provoked are in the [fault catalog](../fault-catalog.md) (16 to 18, and additions to 3 and 6), with their commands and signals. This note keeps the model, the measurements side by side, and what they mean for the experiment.

## What it is

**The API server checks every request in three steps.** Who is calling (authentication), whether they may do it (authorization, RBAC), and whether the object is acceptable (admission). The admin of kind is whoever the client certificate of the kubeconfig names, in the group `kubeadm:cluster-admins`, bound to `cluster-admin`: everything. A pod is its ServiceAccount, and proves it with a token that the kubelet mounts in every pod by default. RBAC gives a ServiceAccount nothing unless a RoleBinding says so: it may only ask who it is and what it may do. A Role is per namespace; a ClusterRole, for the whole cluster.

**Admission runs in a fixed order, for each new pod:**

| Step | What it does | Where its "no" shows |
|---|---|---|
| `LimitRanger` (mutating) | Fills in the requests and limits a container lacks, with the defaults of the namespace's `LimitRange` | — |
| Mutating webhooks | Change the object (the sidecar of Istio, in the mesh block) | — |
| `LimitRanger`, `PodSecurity` (validating) | Maximums of the `LimitRange`; the level of Pod Security Admission | The answer to whoever created the pod |
| Validating webhooks (Kyverno) | Policies in CEL, on the object as the mutations left it | The same |
| `ResourceQuota` | Charges the pod to the namespace, writing the new usage before the pod is stored | The same |

"Whoever created the pod" is the point: for a bare pod it is `kubectl`, which gets a 403 (forbidden); for the pods of a Deployment it is its ReplicaSet, and the refusal only shows in its `FailedCreate` events.

**Pod Security Admission** checks pods against three levels set by labels on the namespace: `privileged` (anything), `baseline` (no host namespaces, no privileged containers) and `restricted` (also non-root, no privilege escalation, every capability dropped, a seccomp profile, only some volume types). Three modes, which can be set at once: `enforce` rejects, `warn` returns a warning, `audit` writes to the audit log of the API server (which kind doesn't keep; its counters, `pod_security_evaluations_total`, do show it). Each mode has a version: `v1.36` keeps the rules of that release.

**Kyverno** adds what Pod Security Admission doesn't check, as a webhook: the API server sends it each pod of the namespaces labeled `security=on` and waits for its answer (up to 10 s). Three policies, only validations ([`kyverno-policies.yaml`](../../kustomize/policies/kyverno-policies.yaml)): requests and limits in every container, images by digest, and no ServiceAccount token. Each also covers the template of Deployments and Jobs, so a Deployment that breaks one is refused at `kubectl apply`. `Deny` refuses; `Audit` lets it in and records it in a PolicyReport, one per object, that a background scan writes ~35-50 s later.

**The security factor by hand** (scenarios B and D, without the mesh; [`kind/README.md`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#the-security-factor-by-hand)):

| Piece | What it protects against |
|---|---|
| Pod Security Admission at `restricted`, `v1.36`, in the three modes | A pod that runs as root, escalates, keeps capabilities or mounts the host |
| Seccomp profile `RuntimeDefault` ([`security.yaml`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/lab/security.yaml)) | System calls no app needs; the one rule of `restricted` the manifests lacked |
| No ServiceAccount token (`automountServiceAccountToken: false`, same patch) | A pod taken over using its token against the API server |
| Kyverno: requests and limits, images by digest, no token | A Deployment that leaves its resources to the defaults; an image that changes under the same tag; a pod that mounts a token |
| NetworkPolicies ([network](network.md)) | A pod reaching a service no rule lets it call, Redis included |
| `LimitRange` and `ResourceQuota` ([`quota-shop.yaml`](../../kustomize/components/security/quota-shop.yaml)) | A container with no limits; a namespace taking the whole cluster |

## How it fails

| Event | What happened | Why |
|---|---|---|
| The token of the catalog, with no Role | 403 to list Secrets; it may only ask who it is | RBAC gives a ServiceAccount nothing by default |
| The same, with a Role that reads Secrets and execs into pods | It read a Secret (200) and the carts of `redis-cart` through an exec | An exec goes from the API server to the kubelet, not over the network of the pods: the NetworkPolicies of Redis don't see it |
| The same, under the NetworkPolicies of the shop | No answer: curl gave up after 5 s | The deny-all also closes the way from the pod to the API server |
| `restricted` enforced with the shop running | Every pod stayed (13 running) | Admission only sees new pods |
| Then a pod-kill of the catalog | 503 for 148.4 s, until the patch; 14 `FailedCreate` in 2 min | The ReplicaSet's new pod broke the level; the Deployment had been accepted |
| A Deployment that breaks the three Kyverno policies | Refused at `kubectl apply`, with the three reasons | The policies also cover the pod template |
| Kyverno's only pod and the catalog's, killed at once, `failurePolicy: Fail` | 503 for 27.2 s instead of 2.2 s | No new pod until Kyverno was ready again, 20 s later |
| The same with `Ignore` | 503 for 2.3 s; a pod with an image by tag got in, reported as failing ~50 s later and still running | The API server let in what it couldn't check |
| Kyverno scaled to 0 | Everything got in unchecked, with either failure policy | Kyverno deletes its webhooks when it stops on purpose |
| The intruder of E3, under the whole factor | Admitted, with the defaults of the `LimitRange`; then no answer from Redis | The `LimitRange` runs before Kyverno; the NetworkPolicies stop it |
| A pod that asks for 2 CPU | 403: `maximum cpu usage per Container is 1, but limit is 2` | The maximum of the `LimitRange` |

Four lessons come out of it:

1. **The token is the weak point, not RBAC.** With no Role, the token of a service is harmless; one Role written "just in case" turns it into the key to every Secret and every pod of the namespace. No service of the shop calls the API, so none needs a token: without it there is nothing to steal, whatever Role someone adds later. Two layers cover each other: RBAC limits what the token can do, and the deny-all keeps the pod from reaching the API server at all.
2. **A Deployment is accepted, its pods are not.** Pod Security Admission checks pods, and the pods of a Deployment are created by its ReplicaSet: a template that breaks the level is accepted with a warning, and the outage comes the next time a pod has to be replaced, with no error for whoever applied it. Kyverno checks the template too, and refuses at `kubectl apply`.
3. **A policy engine is a dependency of the recovery.** With `failurePolicy: Fail`, no pod is created in B and D while Kyverno doesn't answer, and a pod-kill waits for Kyverno; with `Ignore`, the namespace is open while Kyverno is down, and what got in stays, only reported.
4. **The cost of the checks is milliseconds.** Pod Security Admission and the `LimitRange` took 0.1 ms per pod, Kyverno ~5 ms and the quota ~15 ms: the new pod was created ~15 ms later than without them, out of ~1 s until it was ready and 2-2.7 s that the user waited (below).

## How it is measured

- **What an identity may do:** `kubectl auth can-i --list --as=system:serviceaccount:<namespace>:<name>`; from inside a pod, its token as a bearer header ([`kind/README.md`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#rbac-and-the-token-of-a-pod)).
- **What a level of Pod Security Admission would reject:** `kubectl label --dry-run=server` on the namespace, and `kubectl apply --dry-run=server` in a namespace with the `warn` label. The pods it rejected: the `FailedCreate` events of the ReplicaSet and `pod_security_evaluations_total{decision="deny"}`.
- **What Kyverno rejected or would reject:** the answer to `kubectl apply`; the PolicyReports (`kubectl get policyreports -n <namespace>`) and the `PolicyViolation` events.
- **The cost of each step of the admission:** the API server's histograms, two readings around each pod-kill: `apiserver_request_duration_seconds` of `POST` to `pods` (the whole creation), `apiserver_admission_controller_admission_duration_seconds` by plugin (`PodSecurity`, `LimitRanger`, `ResourceQuota`) and `apiserver_admission_webhook_admission_duration_seconds` by webhook (`vpol.validate.kyverno.svc-fail`). They have no namespace label: only one namespace may be under test at a time, as the campaign already requires.
- **The recovery:** a watch on the pods of the service, with the time of the client in milliseconds (`kubectl get pods --watch-only`): the new pod appears and becomes ready. The conditions of the pod only have seconds, too coarse for the milliseconds of the admission.

## What it means for the experiment

**What security adds to the recovery (H4b, that the admission of the new pod slows down the recovery of B and D).** The kill of E2 (pod-kill of `productcatalogservice`, a pod picked at random), six times per scenario, with the watch pod and 20 page loads a second:

| Scenario | New pod in the API | Creation (`POST`) | Of which: quota / Kyverno | Pod ready | The user |
|---|---|---|---|---|---|
| A (manifests) | +85-98 ms | 15-21 ms | — | 0.94-1.11 s | 503 for 0.9-2.7 s (6 of 6) |
| B (security) | +97-117 ms | 24-43 ms | 8-30 / 3-12 ms | 0.77-1.79 s | 503 for 2.0-2.7 s (4 of 6), nothing in 2 |
| C (resilience) | +84-93 ms | 7-19 ms | — | 1.06-2.01 s | Nothing; 0-1 failed pages |
| D (both) | +89-112 ms | 20-34 ms | 10-20 / 3-5 ms | 0.87-1.94 s | One failed request in 2 of 6; 0-9 failed pages |

- **The admission adds ~10-15 ms** (medians of the creation: 17 to 28 ms from A to B, 10 to 25 ms from C to D), mostly the quota, which writes its new usage before the pod is stored. It doesn't show in the time until the pod is ready, which varied more between nodes, nor in what the user saw: with one replica, whether the old pod stopped before or after the new one was ready decided whether there was a 503 at all; with two, the survivor served.
- **So in AKS, H4b is measured with the metrics of the API server,** not only with the two recovery times: the conditions of a pod have one-second steps, and kube-state-metrics only has those. The creation time of pods and the time of each webhook are candidates for the custom metrics of Task 14, if the managed API server of AKS lets Prometheus read them (to check in Azure session 1). `verifyImages` adds a lookup of the signature in the registry, and it is the largest step: 4 to 6.5 s the first time Kyverno sees an image, ~2 ms once it remembers it ([cd.md](cd.md#kyverno-asking-for-the-signature)).
- **The other effects of security on the recovery are not latency, and they are sizing.** A quota with no room for one more pod per Deployment made the new pod wait 6.3 s instead of 1.2 (fault 6); a template that breaks the level of Pod Security Admission never recovers (fault 17); Kyverno down holds every new pod of B and D (fault 18). None of them belongs to what H4b measures, so the campaign has to rule them out: the quota with room ([`quota-shop.yaml`](../../kustomize/components/security/quota-shop.yaml) has it for D), every overlay checked with a dry run, and Kyverno with more than one replica.

**Decided:**

- **Pod Security Admission at `restricted`, version `v1.36`, in `enforce`, `warn` and `audit` at once** (decided). `v1.36` is the version of the cluster in kind and AKS; `latest` could change the rules with an upgrade between the two sessions of the campaign. At the same level, `warn` and `audit` refuse nothing more and cost nothing: `audit` leaves each violation in the audit log, where AKS keeps one, and in the counters. A Deployment that breaks the level already gets a warning with `enforce` alone (measured), and is still accepted: the dry run is the check before applying.
- **The only patch the manifests need for `restricted` is the seccomp profile**, the same in the ten services and `redis-cart`. It goes in the security component with `automountServiceAccountToken: false` (Task 8). RBAC stays out of the factor: no service has a Role, in any scenario.
- **Kyverno 1.20.0 (chart 3.10.0)** (decided): the release the docs give as tested with Kubernetes 1.36 (1.34 to 1.37). From 1.20, Kyverno no longer enforces `ClusterPolicy`: the policies are `ValidatingPolicy` (`policies.kyverno.io/v1`), in CEL.
- **Kyverno only for the namespaces labeled `security=on`, at the level of its webhook** (decided): the API server doesn't even call it for A and C, so they pay nothing for it, and with Kyverno down only B and D stop. Only the admission and reports controllers: nothing uses the other two. ~130 MiB of memory with the shop, for the `sistema` pool.
- **Three policies: requests and limits, images by digest, no token** (decided), all `Deny`. `Audit` would let in what B and D are meant to keep out; the PolicyReports already show the objects that were there before. They validate only: what runs in B and D is what the manifests say. The image rule excepts the `boutique/*` images of kind, built in the nodes; in AKS every image comes from ACR by digest.
- **`failurePolicy: Fail`** (decided). `Ignore` makes B and D open whenever Kyverno is down, and only reports afterwards what got in; and against a Kyverno that hangs instead of refusing, it would still wait 10 s per pod. `Fail` keeps the guarantee, at the cost of tying the recovery of B and D to Kyverno: in AKS, three replicas of its admission controller in `sistema` (Task 13), so that losing one doesn't stop the admission, and never scaled to 0 during the campaign (it would delete its webhooks, and B and D would run without them).

**Pending, on what doesn't exist yet:**

- **The mesh block:** done in the [mesh with security note](mesh-security.md): the proxy's image by digest and its limits within the `LimitRange`, its own token, and the quota with the proxies.
- **`verifyImages`** (Task 10): on the same namespaces and with the same failure policy, tried as a lab with its time and two faults ([cd.md](cd.md#kyverno-asking-for-the-signature)); into B and D with the images of the registry, in the next block.
- **Task 12:** the noisy neighbor of E3 has to fit both the `LimitRange` and the Kyverno rule: it asks for CPU, and its limit comes from the `LimitRange`. Done: 200m of each ([isolation.md](isolation.md)).
- **Task 8:** the quota sized again with the requests of the campaign; `quota-shop.yaml` keeps the rule (two replicas, one more pod per Deployment, and a proxy in each pod since the [mesh with security](mesh-security.md) block).
