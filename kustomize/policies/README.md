# The policies of Kyverno

*[Español](README.es.md)*

[Kyverno](https://kyverno.io) is a program that the API server asks before accepting a pod (a **webhook**). It checks what Pod Security doesn't cover. The policies are installed only once for the whole cluster, and only act on the namespaces with the label `security=on`: B, D, production and the staging. For A and C it isn't even asked.

| File | What it is |
|---|---|
| [`kyverno-policies.yaml`](kyverno-policies.yaml) | The first three below |
| [`verify-images.yaml`](verify-images.yaml) | The one of the signature |
| [`kustomization.yaml`](kustomization.yaml) | Joins the two. Argo CD applies it |

| Policy | What it asks of each pod | Why |
|---|---|---|
| `require-requests-limits` | Each container says how much CPU and memory it reserves and may use | Without it, nothing holds a noisy neighbor back |
| `require-image-digest` | Each image goes by **digest**, the fingerprint of its content (`@sha256:…`) | A tag such as `v1` can be moved to another image; a digest can't |
| `disallow-token-automount` | The pod doesn't carry the token of its ServiceAccount | In a compromised pod, it would be a key to the API server |
| `require-signature` | Each image has the signature of the CD of `main` ([what that signature says](../../ci/README.md#the-signature)) | Only what the project built, tested and scanned runs |

## Decisions

- **`validationActions: [Deny]`:** it refuses, instead of only warning.
- **`failurePolicy: Fail`:** if Kyverno doesn't answer, the pod doesn't get in. With `Ignore` it would get in unchecked, and stay running. The price is that, with Kyverno down, no pod of B or D recovers (fault 18). That is why in AKS it has three copies.
- **The signature is asked of every image of every container,** also of the init ones. With the examples of the documentation, the proxy of Istio, which is among them, got in without a signature (fault 61).
- **30 s of deadline for the signature.** The first time it sees an image, Kyverno takes 4-6 s, and after that ~2 ms. With the 10 s of the other policies, a pod with two new images was refused (fault 62).
- **It is what H4b measures:** how much security delays a new pod. 0 in A and C, milliseconds in kind, and 4-6 s in AKS if it gets a copy that hasn't seen the image. It is measured as it is, because it is what a real cluster with signatures pays.
- **It also looks at the template of each Deployment,** so a bad one is refused when it is applied, and not when it tries to create the pods.
- **Kyverno is never scaled to 0:** it would delete its webhooks and everything would get in unchecked.

## Look at it

```sh
kubectl get validatingpolicies,imagevalidatingpolicies       # all four, READY true
kubectl get pods -n kyverno
kubectl get policyreports -n boutique-d                      # who complies in a scenario: PASS and FAIL
```

**See a refusal.** It creates nothing, it only asks:

```sh
kubectl create deployment test --image=nginx -n boutique-d --dry-run=server
```

`denied the request: Policy require-signature failed: image nginx does not have a digest`. The same command in `boutique-a` is accepted.

**Without a cluster,** the CI checks that the policies let the pods of B and D in, and that they refuse a bad one ([`ci/refused-pod.yaml`](../../ci/refused-pod.yaml)).
