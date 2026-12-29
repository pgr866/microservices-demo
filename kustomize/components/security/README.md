# The security factor

*[Español](README.es.md)*

Everything that sets B apart from A, and D apart from C.

| File | What it is |
|---|---|
| [`kustomization.yaml`](kustomization.yaml) | Joins the others, and labels the namespace for Pod Security and Kyverno |
| [`pod-security.yaml`](pod-security.yaml) | The pod without a token of the API server, and with fewer system calls (seccomp) |
| [`resources.yaml`](resources.yaml) | How much CPU and memory each service reserves and may use |
| [`quota-shop.yaml`](quota-shop.yaml) | What a container gets if it doesn't say it, and the most that the whole namespace may ask for |
| [`netpol-deny-all.yaml`](netpol-deny-all.yaml) | Closes the network: nobody talks to anybody |
| [`netpol-shop.yaml`](netpol-shop.yaml) | Opens who may call whom, and on which port |
| [`mtls-strict.yaml`](mtls-strict.yaml) | Refuses any call without a certificate of the mesh |
| [`authz-shop.yaml`](authz-shop.yaml) | Who may call each service, by the identity of its certificate and not by its IP |

The policies of Kyverno are for the whole cluster, and are apart: [`policies/`](../../policies/README.md).
