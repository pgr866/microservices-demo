# The CD: what goes out, and who believes it

Task 10, but for what needs the cluster. When something is merged into `main`, the images of the shop go out to a registry, scanned and signed, and Kyverno, in B and D, lets in only what has that signature. Here, what a signature says and what it doesn't, how a job of GitHub signs without a key, what a scanner can stop, why the images of others go out with ours, and what asking for a signature costs a new pod. The registry is the one of GitHub (GHCR), in kind and in AKS. The third block puts a public entrance with TLS in front of the shop, and the fourth takes the images that were signed to git by a pull request of the CD. The decisions are in ADR [0023](../adr/0023-what-a-signature-says.md), [0024](../adr/0024-the-images-reach-git-by-a-pull-request.md), [0025](../adr/0025-the-scenarios-run-the-images-of-the-registry.md), [0026](../adr/0026-the-public-entrance.md), [0027](../adr/0027-aks-reads-the-registry-of-github.md), [0028](../adr/0028-the-pull-request-of-the-digests.md) and [0029](../adr/0029-the-cd-with-the-cluster.md); how to run it, in [`ci/README.md`](../../ci/README.md#the-cd) and [`kind/README.md`](../../kind/README.md#the-signature-of-the-cd).

## What goes out, and when

**One job, [`cd.yaml`](../../.github/workflows/cd.yaml), when something is merged into `main` that changes what goes into an image,** or by hand from `main`. It does six things, in this order, and stops at the first that fails:

1. **Builds the ten images once,** as the CI does, with [`e2e/compose.yaml`](../../e2e/compose.yaml), named after the registry and tagged with the commit.
2. **Tries the shop with them** ([`e2e/run.sh`](../../e2e/run.sh)): the same five tests as in every pull request.
3. **Pushes them,** and copies to the same registry the four images of others that run in B and D: Redis, the proxy of Istio, k6 (the Job of `e2e/`) and the noisy neighbor of E3. A copy keeps the digest, the fingerprint of the content: it is the same image, in another place. The copy is made with Docker, the same way in as the push, and both are tried up to three times (fault 63).
4. **Scans the fourteen in the registry,** by the digest that will be signed, with Trivy.
5. **Stops if one doesn't pass:** a critical vulnerability, a secret of any kind, or an image of which Trivy couldn't read the whole. Then nothing is signed.
6. **Signs the fourteen and attaches to each the list of what it carries** (the SBOM), and checks both as Kyverno will.

[`ci/publish.py`](../../ci/publish.py) does the last four; the first two are the same steps as in the CI.

**Only when what goes into an image changes.** Every build gives other digests, also with the same code: the date is inside each image. A merge that only touches a document would publish fourteen new images, fourteen new signatures in a public log, and later a pull request to deploy them ([ADR 0024](../adr/0024-the-images-reach-git-by-a-pull-request.md)). The code of the services is frozen, so this will happen little.

**The images that don't pass stay in the registry, unsigned.** They were pushed to scan them there, and nothing that asks for a signature will run them.

## What a signature says

**A signature says: built by the CD of `main`, tried with the shop, and scanned with nothing critical, by exactly this digest.** Not that the image is safe: a vulnerability can be published tomorrow about what was clean today. Signing means that this job, at this moment, let it out.

**Any other digest is an image that nobody scanned.** The same commit built on this computer gives another digest; so does the same image for one architecture, inside of the list that the registry keeps for all of them. Kyverno refuses both: the signature is of a digest, not of a name.

**What Trivy can't see, it doesn't stop.** Redis and the noisy neighbor are compiled programs copied into their image, with no list of packages: of them Trivy sees the system, not the program. Whoever updates their digest has to look at their version. The same limit as in the CI ([ci-platform.md](ci-platform.md#what-blocks-and-what-informs)).

### Signing without a key

A signature needs a private key, and a key kept as a secret can be stolen, and is valid until somebody notices. Sigstore, the project behind `cosign`, signs without one (*keyless*):

1. **The job asks GitHub for its paper,** the same one that gets the job of `infra.yaml` into Azure: a token signed by GitHub that says which repository, workflow, branch and commit it is (`id-token: write`).
2. **Fulcio, the authority of Sigstore, gives it a certificate for ten minutes** in that name. `cosign` makes a key pair for the job, signs, and throws the private key away.
3. **Rekor, its public log, writes down the signature,** with the certificate. Whoever checks it later sees that it was made while the certificate was valid, and that it can't have been rewritten.

**Who signs is the workflow at its branch:** `https://github.com/pgr866/microservices-demo/.github/workflows/cd.yaml@refs/heads/main`. Kyverno believes that, letter by letter, and nothing else. A workflow of another branch, of another repository or of the same repository with another name signs in vain.

**What the public log keeps of us.** It can't be deleted, so it was looked at before signing. A certificate of GitHub has: the repository and its owner, with their numbers; the workflow, the branch and the commit; how it was started; that the machine was of GitHub; and the link to the run. All of it is already public on GitHub. Nothing of Azure, which the CD doesn't touch, nor any email. Read on the certificate of another project, and checked again on ours after the first run.

### Who may write and sign

**The paper that signs as us is the most valuable thing that the job has.** Whoever has it can sign any image, and Kyverno would let it into B and D. So, next to it, no code of others but the action that downloads the repository: no cache that another job left, no action to log in or to sign. The tools are in [`ci/Dockerfile`](../../ci/Dockerfile), each one fixed by its digest, as in the CI.

**Pushing isn't the boundary; signing is.** Any workflow of the repository may push to its packages, also from a branch. What it pushes doesn't have the signature of `main`, and the policy refuses it.

**The CI keeps the list** ([`ci/jobs.toml`](../../ci/jobs.toml)): only two jobs may write or ask for their paper, the one that gets into Azure and this one, each with its rules. It is tried by giving those things to others, 21 ways, and each one has to be noticed: a job of the CI that asks to push, the CD in the pull requests or from another branch, with the environment of Azure, with an action of others or a secret, a policy that believes another workflow, any branch or another issuer, or that asks for the signature of only some images.

**Azure doesn't let the CD in.** Azure believes only the paper of a job of the environment `azure`, which asks for approval and only admits `main` ([ADR 0020](../adr/0020-the-job-that-gets-into-azure.md)). The CD has none. One identity per door.

## The images of others

**In B and D only what we signed runs.** That is the point of asking for a signature, and four images of others run there: Redis in the shop, the proxy of Istio in every pod, k6 in the Job of `e2e/`, and the noisy neighbor and the intruder of E3. None of them is signed by us at its source; some aren't signed at all.

**So they are copied as they are, scanned, and signed like ours.** Where each one comes from, by its digest, is on a list, [`ci/mirrors.toml`](../../ci/mirrors.toml), which is what the CD copies; the manifests name the copy. The CI renders B and D as Argo CD deploys them and checks that every image that runs there is of the shop or a copy on that list, and that the CD signed it.

**A signature of ours on an image of others says that we looked at it:** this digest, scanned on this day. Not that we wrote it.

## The registry is public

**Decided by the author.** kind and Kyverno read the images and their signatures with no password, and it is free. Nothing in them is secret: the code is public, Trivy looks for secrets and the CD stops on one, and the public log of Sigstore names each digest anyway.

**Private would have meant a password of the author's account** on this computer, in every node of kind and in Kyverno, and put again by a script in each namespace, which is born and dies with each run: the first secret of the shop, for nothing in AKS, where the images come from ACR.

**There was nothing to do for it.** GitHub's documentation says that a new package is born private. Those of the first run were born public and linked to the repository: the job pushed them with the token of this repository, which is public, and they took its visibility. Once public, a package of GitHub can't be made private again.

## Kyverno, asking for the signature

**A fourth policy, of another kind** ([`kustomize/policies/verify-images.yaml`](../../kustomize/policies/verify-images.yaml)): the other three look at the pod; this one goes to the registry for the signature of each of its images, checks the certificate against the keys of Sigstore, and the identity letter by letter. Like them, only in the namespaces with security, it refuses, and if Kyverno doesn't answer, the pod isn't created.

**First a lab, then in B and D.** In B and D only images signed from `main` could run, and they didn't exist until the first block was merged. The second one put the images of the registry in the six scenarios of kind and the policy in B and D ([below](#the-images-of-the-registry-in-the-scenarios)).

**Tried before ours existed, with images of another project signed from GitHub:** [podinfo](https://github.com/stefanprodan/podinfo) signs its releases in the same way, and in the same format that our `cosign` writes. With the policy believing its workflow:

| What | What Kyverno said |
|---|---|
| Its image, by the digest that was signed | Yes |
| The same image, by the digest of one architecture | No: no signature for that digest |
| An image with no signature (Redis) | No |
| An image signed by somebody else (`cosign` itself, signed by an account of Google) | No: another identity |
| Its image, with the policy believing our CD | No: «expected … microservices-demo/…/cd.yaml@refs/heads/main, got … podinfo/…/release.yml@refs/tags/6.17.0» |
| Its image, in a namespace with the mesh | No, naming the proxy of Istio, twice |

**It sees the proxy, and only because it asks for every image.** Istio adds the proxy among the containers of start (the sidecar, and its check of the network), not among the containers, which is all that the examples of Kyverno's documentation look at. What saves it is something else: asked for the signature of every image, Kyverno refuses any of them that no check verified. The examples ask only for those of one registry, and that way the proxy, from Docker Hub, got in without a word (fault 61).

**Its time** (the same webhook, on its own, as in the [security block](security.md#how-it-is-measured)):

- **The first pod after Kyverno starts: 6.5 s.** It downloads the keys of Sigstore, and goes to the registry for the signature.
- **The first pod with an image that it hasn't seen: 4.3 to 4.9 s.** Several trips over the internet, from this computer to GitHub and to Sigstore.
- **After that, about 2 ms,** like the other three policies together: Kyverno remembers what it checked (an hour, by default, its documentation says).
- **A pod with two images that it hasn't seen took 9.4 s,** and with the 10 s that the other policies have to answer, it was refused (fault 62). This one has 30, the most that the API server allows.

**What it means for H4b** (that the admission of the new pod slows down the recovery in B and D). In the pod-kill of E2 the new pod has an image that Kyverno checked minutes before, when the scenario was deployed: 2 ms. But in AKS there will be three copies of Kyverno, each with its own memory, and the new pod can go to one that never saw that image: seconds, and only sometimes. The next branch measures it before deciding anything.

**And the number of H4b will have to change.** Kyverno counts the time of each question that the API server asks it, and now there are two per pod, one for the three policies and one for this. The rule divides by the questions ([ADR 0022](../adr/0022-the-time-of-the-admission.md)), so it would give half of what a pod waits. With the policy in B and D, it has to divide by the pods.

## What is tried before merging, and what only after

**Before, here and in the CI:**

- The whole CD against a registry on this computer, with a key of test and nothing in the public log: the ten pushed, the four copied with their same digest, the fourteen scanned, signed and with their list, and both checked as Kyverno will. The list of `cartservice` has its libraries of .NET, which Trivy sees only on the list that the build leaves.
- The gate, against the real Trivy: an old image of Node, with 3 critical vulnerabilities; Trivy without its list of vulnerabilities; and an image of which it didn't read the libraries. The three stop it.
- In the CI, `ci/publish.py` against a Trivy and a registry that aren't there: it signs all or none, and says why, in seven cases. A copy with the check of the gate moved after the signature: four of them noticed it.
- The policy in kind, with podinfo.

**Only once merged:** the job runs only in `main`, and the signature with our name only exists there. The first run said whether GitHub lets the job create the packages and sign, and what the public log keeps of ours; then, the policy in kind with our images. [Below](#the-first-runs).

## The first runs

**The first one stopped copying Redis.** The ten images of the shop went up, each one to a package that GitHub created for it; Redis, copied with another tool and the same login, was refused one of its writes, in a package that the copy itself had just created (fault 63). Nothing was signed, as it has to be: those ten images stay in the registry, and no policy that asks for a signature lets them in.

**The second one, after copying with Docker and trying up to three times, signed the fourteen in 6 min.** The ten of the shop, freshly built, with nothing found; those of others, with what Trivy finds in them and nothing critical.

**The packages were born public,** linked to the repository: there was nothing to make public by hand.

**What the public log keeps of us,** read on the certificate of a signature of ours: the workflow at `main`, the repository and its owner with their numbers, the commit, that it was started by a push, that the machine was of GitHub, that the repository is public, and the link to the run. The same as in the certificate of podinfo, and nothing of Azure or any email.

**The policy in kind, with our images:**

| What | What Kyverno said |
|---|---|
| Our image of `frontend`, by the digest that the CD signed | Yes: 6.2 s the first time, 0.12 s the second |
| The same `frontend`, pushed by the run that stopped | No: pushed, never signed |
| Redis, from Docker Hub | No |
| Redis, our copy: the same digest | Yes: the signature is next to the image, in our registry |
| The proxy of Istio, our copy | Yes |
| Our `frontend`, in a namespace with the mesh | No, naming the proxy that istiod adds, which comes from Docker Hub |
| podinfo | No: another identity |

**Its time, with ours,** creating pods for real: 6.2 s the first one after Kyverno starts, 4.2 s the first one with another image, and ~2 ms after that. Six minutes later it still remembered it: 8.5 ms. In a run of the campaign the pod-kill comes 5 min after the scenario is deployed: with one Kyverno, as in kind, the new pod doesn't pay the seconds. With three, as in AKS, it is to be seen.

**What was left for the second block, and is done:** istiod adds the proxy from our registry (the same digest, our copy), and the scenarios name the images of the shop and of others in it ([below](#the-images-of-the-registry-in-the-scenarios)).

## The images of the registry in the scenarios

The second block. Until then the scenarios of kind ran the images built on this computer, which nobody signs.

**Where each scenario names its images.** The six run those of the registry, by their digest, so that the four keep running the same ones:

- **The shop:** a component with each image by the digest that the CD signed from a commit, which the ApplicationSet adds to each scenario, the same in AKS ([below](#one-registry-for-both-clusters)). It is written by [`ci/component.py`](../../ci/component.py), which checks each signature as Kyverno will, before writing it: a digest that the CD of `main` didn't sign never gets into git.
- **The images of others,** by the copy that the CD keeps, with the same digest: Redis through the same component, since the base still names it where it comes from; the proxy of Istio, k6 and the neighbor in their own files. Where each one comes from is on a list, [`ci/mirrors.toml`](../../ci/mirrors.toml), which is what the CD copies.
- **The base, and the shop by hand,** go on with the images built here. Applied by hand, a scenario without its component is refused in B and D: a scenario is deployed with Argo CD.

**The policy, in B and D,** next to the other three. The rule of images by digest lost its exception for the images built here.

**The first deployment is slower:** D took 89 s instead of 20 to 45, the first time. Each node downloads the images, and Kyverno checks each signature for the first time. The next one, B, 38 s.

**Kyverno is asked twice for each pod of B and D:** once for the three policies, once for the signature. Its counters say how long each question took, not about which pod, and the number of H4b divided by the questions, so it would have given half of what a pod waits. Now it is divided by the pods that istiod admitted, one per pod in the four scenarios ([ADR 0025](../adr/0025-the-scenarios-run-the-images-of-the-registry.md)). Seen killing the pod of the catalog: two questions, one pod, each time.

**What it costs, killing the pod of the catalog five times in each:**

- **Kyverno, with the new pod:** 5.2 ms in D and 5.3 in B, against 3.3 and 8.9 with one question before the signature. Its image was seen when the scenario was deployed, and Kyverno remembers it.
- **The whole creation of the pod:** 35 to 46 ms. The new pod was ready seconds later: the signature doesn't show in the recovery.

**The short plan, again, with the pod-kill in B and D** (six runs, all valid at the first try):

- **B:** the user, served again 4.4 s after the kill (3.8 to 4.1 in the pilot), and Kyverno 6.2 ms with the new pod.
- **D:** the user noticed nothing, as before; Kyverno 28.6 ms, in a minute in which the whole admission was slow (134 ms to create the pod, istiod 23 ms).
- **A:** served again at 4.3 s, against 3.3 to 4.0 in the pilot; it asks for no signature. One run, with its pod ready to the second: within what varies.
- **C:** nothing; and the intruder got in in A and not in B, stopped by the NetworkPolicy.

**In AKS it is to be seen:** with three copies of Kyverno, each with its memory, the new pod of a pod-kill may go to one that never saw its image, and pay 4 to 6 s.

## The public entrance

The third block: the door of the shop from the internet, with TLS, for the CD to have a production. Nothing of the experiment comes in through it: k6 calls `frontend` inside the cluster ([`entrance/`](../../entrance/README.md), [ADR 0026](../adr/0026-the-public-entrance.md)).

**A Gateway of Istio** (decided by the author): istiod makes from it one more proxy, of the same image and version as the mesh, with an identity of the mesh. So it reaches the `frontend` of B and D with mTLS `STRICT` and the rules by identity as they are, which was what was left of the security of the mesh (Task 4). Envoy Gateway, which AGENTS.md said, would have been one more controller, outside the mesh.

**It shows the scenario that plays production, C** (decided by the author), a value of the session; **none in the campaign,** so that what comes from the internet doesn't reach what is measured. Each scenario lets it reach its `frontend` from another namespace, with an object that has no pod and no traffic.

**The certificate, from cert-manager,** made from the Gateway itself: a test authority of its own in kind, Let's Encrypt in AKS. By plain HTTP, only a redirection to HTTPS.

### Secure only over TLS

`frontend` was to make its cookies `Secure` and send HSTS (the header that tells a browser to always use HTTPS for that name) once there was TLS. But a cookie `Secure` isn't sent back by plain HTTP, and k6 calls `frontend` by plain HTTP inside the cluster: the load and the witness would have lost their session and their cart, and the experiment would have changed.

**What arrives to the application, seen in kind before writing anything** (an echo of headers behind the mesh, and the entrance in front):

- **From inside the mesh, as k6:** «by HTTP», though between the two proxies it goes encrypted. The caller's proxy writes it.
- **Through the entrance:** «by HTTPS», and the entrance writes it **over** what the client sent: it can be believed.
- **Inside, somebody can say «HTTPS» by hand:** it only gets cookies that its own HTTP won't send back.

**So `Secure` and HSTS only when the request came over TLS,** in one function of `frontend`. Its tests, and `smoke.js`, look at both ways in. This went in its own pull request, first: the CD had to sign the new image before the entrance could be tried in D.

### Tried in kind

**In D, with all its security, the entrance to its frontend:** the page by HTTPS with a certificate valid for the test authority, the cookie `Secure` and HSTS; by HTTP, a 301 to HTTPS; without the authority, the certificate refused. The whole test of the shop through it, 30 checks of 30.

**Two things that only showed when the session was put up:**

- **cert-manager wanted to write in `kube-system`,** where its chart keeps who leads among its copies, and its project in Argo CD refused it. It keeps it in its own namespace now. A limit that did its job.
- **The entrance was ill until the scenario of production was up,** and the session, which waits for everything to be healthy, never ended (fault 64): the check that Argo CD brings for a route also asks that what it sends to exists, and the scenarios are deployed when a run asks for them. Ours says that a route is healthy once its Gateway accepts it, with where it sends in its message.

**The short plan, again** (a service changed): the six runs valid at the first try. A, served again 3.3 s after the kill; B, 4.5; C and D, nothing; the witness, which goes in by plain HTTP, buying as always; the intruder in A and not in B.

**What it costs:** a session takes ~4 min to be up in kind instead of ~2. In AKS, on the machine of the tools, 20m for the proxy and 30m for cert-manager; 141m remain of the 191m. cainjector, one of the three pods of cert-manager, uses 94 MiB: it keeps in memory every Secret that may hold a certificate.

## The pull request of the digests

The fourth block, its first half. Argo CD only deploys what is in git, and `main` takes nothing but pull requests, from nobody: so the images that the CD signs reach git by a pull request of the CD, whose merge is the approval to deploy them ([ADR 0024](../adr/0024-the-images-reach-git-by-a-pull-request.md)). It doesn't need the cluster: it was built before it, and it is the same in kind and in AKS.

### One registry for both clusters

**AKS runs the images of the registry of GitHub, the same digests as kind** (decided by the author, [ADR 0027](../adr/0027-aks-reads-the-registry-of-github.md)). The plan was a registry of Azure for AKS, and three things that are known now weighed against it:

- **Kyverno has to read the signatures.** The registry of Azure, in its cheapest tier, lets nobody read without a credential: Kyverno would have needed one. The one of GitHub is public.
- **Pushing to Azure means getting into Azure,** and the only door asks the author for an approval each time ([ADR 0020](../adr/0020-the-job-that-gets-into-azure.md)). The CD would have waited for it, also on the days with no registry.
- **The images of others are named by their copy in their own files** (the proxy, k6, the neighbor, the intruder): they would have needed another version for AKS.

So one component of images, the same in both, and the registry of Azure leaves Terraform with its permission: 5 to 9 € less, one permission less for the identity of GitHub, and what is measured in kind and in AKS runs the same bytes. The machines of AKS download the images from GitHub before the first run, as they did from Azure. What was left of it in Azure, an empty group with a permission of the identity of GitHub to give, the bootstrap deletes at the beginning of the second session.

### What the job does

**A second job of the CD, `digests`, after the one that signs** ([`ci/propose.py`](../../ci/propose.py)):

1. **Writes the component** with `ci/component.py`, which checks each signature as Kyverno will. If one is missing, it stops.
2. **If nothing changed, nothing more.** With the same images, there is nothing to propose.
3. **Commits it alone, on its own branch,** `cd/images`, from the commit that the CD built, and pushes it, written again each time.
4. **Opens the pull request, or brings up to date the one that is open:** one at most.
5. **Says that its CI waits for an approval** ([below](#who-runs-its-ci)).

**Every run that signs proposes** (decided by the author, [ADR 0028](../adr/0028-the-pull-request-of-the-digests.md)). Each build gives other digests, also with the same code, so each run of the CD has something to propose; the code of the services is frozen, so there will be few.

**Merging it deploys nothing by itself.** A scenario takes the new images when it is deployed again ([ADR 0008](../adr/0008-scenarios-deployed-on-request.md)); the one that plays production, when a session asks for one, within 3 min ([ADR 0029](../adr/0029-the-cd-with-the-cluster.md)). Going back is reverting it.

### Who runs its CI

**GitHub's documentation says that it doesn't run the workflows of a pull request opened with the token of a workflow,** so that one workflow can't start another, and that one another, for ever. And `main` requires the check `ci`: without it, the pull request would wait for good. The same documentation names the way out: a workflow asked for by hand (`workflow_dispatch`) does run. So the first version asked for the CI on the branch.

**What GitHub did, on the first run:** it created the CI of the pull request, and held it, as it holds that of a first contribution to the repository, until somebody who may write in it approves it. The CI asked for by hand ran green on the same commit, and didn't count: the pull request showed no check, and the rule of `main` kept it blocked. What a document says of a service is a hypothesis until the service is asked.

**So the author lets it run:** «Approve workflows to run», in the pull request, and then it runs as in any other, and its check is the one that counts. The CI asked for by hand, and the permission to ask for it, went in the next pull request. The other ways were a key of a person or of an application of GitHub, kept as a secret that writes in the repository; one click is cheaper, and it is a look at what the CD proposes before the merge approves it.

**Its merge doesn't build again.** The CD runs only when what goes into an image changes, and the component isn't among it. If it were, each merge would build, sign and open another pull request, for ever: the CI checks that it isn't.

### Who may do what

**The job that writes isn't the one that signs:** whoever may write in the repository doesn't sit next to the paper that signs, nor next to who may push images. `digests` may push its branch and open the pull request (two permissions, to write), and nothing else. `main` stops it anyway: it takes nothing but pull requests, also from GitHub Actions.

**The CI keeps it so** ([`ci/jobs.toml`](../../ci/jobs.toml)): eleven more ways of giving it too much, each one noticed, and 32 in all. With the paper that signs, with the packages, starting other workflows, before the images are signed, from any branch, with code of others, a secret or the environment of Azure, not through `propose.py`, and a CD that runs for its own component. And one more for every other job: the permission to ask for workflows.

**The repository has to let GitHub Actions open pull requests,** a setting that only the author can turn on. Without it, the CD says which one, and fails.

### Tried before merging, and what only after

**Before, here and in the CI:**

- **Against a GitHub and a repository that aren't there,** in six cases: the first time, again with other images, with the same ones, an image that isn't signed, a repository that doesn't let Actions open pull requests, and a GitHub that doesn't say which are open. Each one says why, and only its branch is pushed.
- **Broken on purpose,** each time noticed: pushing to `main`, opening a second pull request instead of bringing up to date the first, and, in the first version, not asking for the CI.
- **The component, for real,** against the registry and Sigstore, from the last run of the CD: the 14 signatures checked, and nothing different but the comment at its head.

**Only once merged:** that GitHub lets the token of the job open the pull request, and how its CI runs.

### The first run

**The CD of the merge, green in its two jobs:** the fourteen images built, tried, scanned and signed, and then the branch `cd/images` with the new component, the pull request opened, by `github-actions`, with that file alone changed, and the CI asked for. The setting that lets Actions open pull requests was what made it possible.

**And its CI, as told [above](#who-runs-its-ci):** the one asked for by hand, green and not counted; the one of the pull request, held for the author. Fixed in the next pull request, which takes the CD again: its run brings the same pull request up to date with new images.

**The run of that fix stopped pushing the images:** the registry refused one of the ten in passing («unknown blob»), and nothing was signed, as it has to be. Started again, the same job went green, and brought the pull request up to date: the same one, with only the component, and its CI held again. The copies of the images of others were tried up to three times since fault 63; the push of the shop wasn't, and is now, the same way.

**Then the author approved its CI and merged it** (#59): the CI of the pull request ran green once approved, and its check was the one that let the rule of `main` merge it. After the merge only the CI of `main` ran, not the CD: nothing was built again. Argo CD read the new commit, synced and healthy; the scenarios take the new images the next time that they are deployed.

**To be seen on the next one:** whether GitHub holds its CI again, or runs it by itself now that the job has a merged contribution.

## Lessons

1. **A signature is a promise about a moment, by one digest.** What it promises is written in the order of the job: signed last, and only if all passed.
2. **The boundary is who may sign, not who may push.** Pushing is open to any workflow of the repository; signing as `main`, only to one job, with nothing of others next to it.
3. **Asking for something of some images lets the others in.** The proxy isn't among the containers, nor in our registry.
4. **A slow «yes» isn't a «no»,** but a deadline turns it into one.
5. **A pipeline that writes to git has to know what it doesn't run for.** Otherwise its own merge starts it again.
6. **What a document says of a service is a hypothesis until the service is asked.** GitHub's way to run the CI of a pull request of a workflow ran, and didn't count.

## Pending

- **What needs the cluster,** prepared without Azure and checked in the second session ([ADR 0029](../adr/0029-the-cd-with-the-cluster.md)): the staging with D, by hand and with the approval of the environment; the scenario that plays production following `main`, only when a session asks for one; and the entrance with its public address, the free name of Azure and Let's Encrypt.
- **The time of the signature with three copies of Kyverno,** measured as it is in the second session: how often the new pod pays the seconds.
- **A critical vulnerability with no fix** would stop the CD until there is one. If it happens, it is accepted with its reason in a file, as the findings of `kube-linter`.
