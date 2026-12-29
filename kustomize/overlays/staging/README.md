# The staging

*[Español](README.es.md)*

Where the CD tries its new images before production: scenario B without Chaos Mesh, in the namespace `boutique-staging`. Its job deploys it, looks at its tests and deletes it ([`ci/`](../../../ci/README.md#the-staging)).

| File | What it is |
|---|---|
| [`kustomization.yaml`](kustomization.yaml) | The base, the components `mesh` and `security`, the tests of the shop ([`e2e/`](../../../e2e/README.md)), and less CPU, to fit next to production |
| [`namespace.yaml`](namespace.yaml) | Its namespace. Deleting it deletes everything inside |
