# The images

*[Español](README.es.md)*

Which exact image each service runs, the same in every scenario, in kind and in AKS.

| File | What it is |
|---|---|
| [`kustomization.yaml`](kustomization.yaml) | The ten images in the registry of GitHub and our copy of Redis, each by its digest, the fingerprint of an exact image |

Nobody writes it by hand: [`ci/publish.sh`](../../../ci/publish.sh) does, after signing the images, in the pull request of the CD ([`ci/`](../../../ci/README.md#the-images)).
