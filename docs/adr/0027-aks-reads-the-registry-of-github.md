# 0027. AKS runs the images of the registry of GitHub, as kind does; the registry of Azure goes

- Status: Accepted
- Date: 2026-12-17

## Context

Until now the plan was a registry of Azure (ACR Basic) for AKS: the CD would publish to the registry of GitHub (GHCR) until the second session, and then to ACR, with only the address and the way in changed ([ADR 0023](0023-what-a-signature-says.md)). Since then, three things are known:

- **The images and their signatures are already in GHCR,** public, with the copies of the images of others that run in B and D, and the six scenarios of kind run them by their digest ([ADR 0025](0025-the-scenarios-run-the-images-of-the-registry.md)).
- **Kyverno has to read the signatures from the registry.** ACR Basic doesn't let anybody read without a credential: Kyverno would need one, a secret in its namespace, or the identity of the machines through the network of Azure, untried. GHCR is read with no password.
- **To push to ACR, a job has to get into Azure,** and the only door is the environment `azure`, with the approval of the author ([ADR 0020](0020-the-job-that-gets-into-azure.md)): the CD would wait for an approval each time, also on the days with no registry, or the images would be copied by hand in each session. And the proxy of Istio, k6, the noisy neighbor and the intruder, which name the copy in GHCR in their own files, would need another file for AKS.

## Decision

**AKS runs the images of the registry of GitHub, the same digests as kind** (decided by the author): one component of images for both ([`kustomize/components/images-ghcr`](../../kustomize/components/images-ghcr)), which the ApplicationSet adds to every scenario wherever it is. The files that name the images of others don't change.

**The registry of Azure leaves Terraform:** its folder, the permission of the machines to download from it, the permission of the identity of GitHub to give that one, its group, and what the net and the questions of a session did with it. The group and that permission are in Azure since the bootstrap; the bootstrap deletes them the next time that it runs, at the beginning of the second session.

## Consequences

- **What is measured in kind and in AKS runs the same images,** byte by byte, which is one thing less that differs between them.
- **The CD doesn't get into Azure,** and no secret is added. One identity per door, as before: GitHub signs, Azure lets in the environment `azure`.
- **5 to 9 € less,** of the 83: the registry was paid by the day, from the second session to the end.
- **The machines of AKS download the images from GitHub, over the internet.** They are put in every node before the first run (`campaign/campaign.py`), so the time to recover doesn't include a download; a pod-kill doesn't download again. If GitHub doesn't answer while a session is put up, it waits.
- **The images are public,** as they already were: the code is public, and Trivy and the CD stop on a secret.
- **The identity of GitHub has one permission less in Azure,** and nothing to do with a registry: the pipeline of the infrastructure (Task 11) only creates and destroys the cluster and Argo CD.
- **The project shows less of Azure:** no registry of its own. What it shows instead is one registry for both clusters, with the signatures next to the images.
- **The first session used ACR, with images pushed from this computer** ([`docs/notas/azure-session.md`](../notas/azure-session.md)): what it said about the permission of the machines to download is history, and the question of the images now asks for those of GitHub.
