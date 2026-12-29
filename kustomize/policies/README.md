# The policies of Kyverno

*[Español](README.es.md)*

What Kyverno asks of each new pod of B and D. They are installed once for the whole cluster, and act only on the namespaces with the label `security=on`. If Kyverno doesn't answer, the pod doesn't get in.

| File | What it is |
|---|---|
| [`kyverno-policies.yaml`](kyverno-policies.yaml) | Each container says what CPU and memory it needs, its image goes by digest, and the pod has no token |
| [`verify-images.yaml`](verify-images.yaml) | Each image has the signature of our CD |
| [`kustomization.yaml`](kustomization.yaml) | Joins the two. Argo CD applies it |
