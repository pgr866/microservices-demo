# 0030. The staging is B, asked of Argo CD by a job that gets into the cluster with the pass of Azure; and the entrance of AKS only with a production

- Status: Accepted; production is a scenario of its own, and the staging, next to it, reserves less, since [0040](0040-production-is-a-scenario-of-its-own.md); the CI doesn't keep `ci/jobs.toml` since [0038](0038-the-tools-check-and-sign.md); its job is three commands of `kubectl`, since [0039](0039-azure-with-terraform-and-a-few-commands.md)
- Date: 2026-12-17

## Context

[ADR 0029](0029-the-cd-with-the-cluster.md) decided what is left of the CD and when it runs: the staging by hand, with the approval of the environment `azure`, of scenario D with the images of the pull request of the digests; a production that follows `main` only when a session asks for one, none by default; and the time of the signature with three copies of Kyverno, measured as it is. It left how: how the staging is deployed and where, how a job of GitHub gets into a cluster of AKS, which nobody had tried, and what the CI asks of that job. The pipeline of the infrastructure (Task 11) needs the same way in, to install Argo CD.

Three things were found before writing it:

- **D doesn't fit next to C.** Added up as the CI adds them, with the proxies and what Azure puts in each machine: D takes 3,430 of the 3,800m of the two machines of the shop, and C 420m more, 21 proxies of 20m. 50m are missing, and more once the requests of Task 8 are fixed. ADR 0026 said that C fitted next to a staging in D; it hadn't been added up. B fits next to C (1,260 of 1,900m in the fuller machine), and D next to A (with 70 to 80m left).
- **The balancer of Azure would have taken the entrance for down.** istiod marks the ports of the Service that it makes for a Gateway as `http` and `https`, and since Kubernetes 1.24 Azure probes such a port with a GET of `/`, which has to answer 200 ([the cloud provider of Azure](https://cloud-provider-azure.sigs.k8s.io/topics/loadbalancer/)). The entrance answers 301 by HTTP, and by HTTPS only to whoever says its name.
- **The free names of Azure aren't on the public suffix list** (16 December 2026). Let's Encrypt gives 50 certificates a week to each registered domain on that list; unless it has an exception for them, every `*.cloudapp.azure.com` counts as `azure.com`, shared with everybody.

## Decision

**The staging is scenario B, not D** (decided by the author): all the security of D, which is what a change of images can break, the signature, the admission, the policies of the network and of the mesh, the quota; without the resilience, which C has, and a change of images doesn't touch. It changes ADR 0029. In its own overlay, [`kustomize/overlays/staging`](../../kustomize/overlays/staging/kustomization.yaml), in the namespace `boutique-staging`, without Chaos Mesh nor the entrance; the CI checks that it is B and nothing else.

**Argo CD deploys it** (decided by the author): one more application of the ApplicationSet, `boutique-staging`, which deploys nothing by itself, as the scenarios. The job asks for the sync of the last commit of the pull request; the test of the shop goes in the overlay as a hook of Argo CD, a Job that it runs once everything is healthy, and the sync ends with it; then the job deletes the application, and with it the namespace, however it went, also when it is cancelled. It is deployed as the production is, the job writes no object of the shop, and a staging launched in the middle of a run would be seen by the run, which refuses any sync.

**What is staged is what merging gives.** The pull request has to be open, from `cd/images` of this repository into `main`, change nothing but the component of the images, have all of `main` and its CI green; its last commit is deployed. And it only goes up next to the production, if it is A or C: with another scenario up, or a run of the experiment, the job says no.

**The job gets into the cluster with the identity of GitHub that there is** (decided by the author), from its paper to a pass of Azure, as the job of the infrastructure ([ADR 0020](0020-the-job-that-gets-into-azure.md)), and from there: a third pass, for the application that every AKS with Entra ID believes, and the address of the cluster and its certificate, which Azure gives to whoever may get in. No kubelogin nor `az`: HTTP by hand, in [`azure/infra.py`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/azure/infra.py), where the pipeline of the infrastructure will take it from. **That identity is an administrator of the cluster,** to install Argo CD; what limits the job is its script, [`azure/staging.py`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/azure/staging.py), which may write two things, the sync of its application and its deletion, and the CI, which looks that it can't do more. A second identity, narrower, would have needed a role of Kubernetes with its number, which can't be in git, a new environment and changes in the bootstrap, and nothing of it could be tried without Azure.

**Its rules in `ci/jobs.toml`,** a kind of job of its own: of the environment `azure`, only by hand, to read the repository and the pull request and to ask for its paper, nothing that writes in GitHub, no code of others, `exec docker run` last, only `azure/staging.py`, and without the secret of the state. The number of the pull request goes by the environment, never written into the command.

**The production is the value of the session** ([ADR 0029](0029-the-cd-with-the-cluster.md)): for that scenario, and only for it, the ApplicationSet adds the automated sync. `argocd/scenario.py production <scenario|none>` changes it, in kind and in AKS; taking it away takes the scenario down. The campaign, `argocd/scenario.py` and the questions of a session refuse to work with one.

**In AKS, the entrance only exists with a production** (decided by the author): without one, as in the campaign, no Gateway, no public address and no certificate asked for. In kind it is always there, with no address of outside. **The balancer of Azure probes its two ports by TCP,** and the CI looks that it does. **The server of Let's Encrypt is a value,** so that going to its staging server, which has room but whose certificates no browser believes, is one line.

## Consequences

- **Tried in kind,** with C as production: the staging up, the test of the shop passed (81 things), and nothing left 15 s after, in 2 min; a staging with an image that the CD didn't sign, refused by Kyverno with its reason; one cut halfway, taken down. And the production following a lab branch by itself: 2 min 52 s from the push to the new `frontend`, without a single page failed for the user who watched.
- **Two approvals before a production gets new images,** as ADR 0029 said: the environment for the staging, and the merge of the pull request.
- **The job is as powerful as the identity,** and its script is the limit: who may change `main` may change it. It is the same as with the job of the infrastructure, and `main` only takes pull requests with the CI in green.
- **What only the second session says:** that Azure gives the pass for the cluster and the cluster takes it; that the balancer lets the entrance in, Azure gives its name and Let's Encrypt signs it, or refuses for the limit of `azure.com`; that B fits next to C in those machines; and how often the new pod pays the signature with three copies of Kyverno.
- **What only the first run after merging says:** that GitHub runs the workflow, gives the paper to the job and lets it read the pull request.
- **A session moved to another branch at the same commit read the branch before** (fault 65): `kind/up.sh` asks Argo CD to render it again.
