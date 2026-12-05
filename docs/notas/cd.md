# The CD: what goes out, and who believes it

The first block of Task 10. When something is merged into `main`, the images of the shop go out to a registry, scanned and signed, and Kyverno, in B and D, lets in only what has that signature. Here, what a signature says and what it doesn't, how a job of GitHub signs without a key, what a scanner can stop, why the images of others go out with ours, and what asking for a signature costs a new pod. Until the second session in Azure, the registry is the one of GitHub (GHCR) instead of ACR: the rest is the same, and only the address and the way in change. The decisions are in ADR [0023](../adr/0023-what-a-signature-says.md) and [0024](../adr/0024-the-images-reach-git-by-a-pull-request.md); how to run it, in [`ci/README.md`](../../ci/README.md#the-cd) and [`kind/README.md`](../../kind/README.md#the-signature-of-the-cd).

## What goes out, and when

**One job, [`cd.yaml`](../../.github/workflows/cd.yaml), when something is merged into `main` that changes what goes into an image,** or by hand from `main`. It does six things, in this order, and stops at the first that fails:

1. **Builds the ten images once,** as the CI does, with [`e2e/compose.yaml`](../../e2e/compose.yaml), named after the registry and tagged with the commit.
2. **Tries the shop with them** ([`e2e/run.sh`](../../e2e/run.sh)): the same five tests as in every pull request.
3. **Pushes them,** and copies to the same registry the four images of others that run in B and D: Redis, the proxy of Istio, k6 (the Job of `e2e/`) and the noisy neighbor of E3. A copy keeps the digest, the fingerprint of the content: it is the same image, in another place. The copy is made with Docker, the same way in as the push, and tried up to three times (fault 63).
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

**So they are copied as they are, scanned, and signed like ours.** The CD finds them where the manifests name them, by their digest, so that a change of version is copied in the next run. The CI renders B and D and checks that every image that runs there is of the shop or copied by the CD.

**A signature of ours on an image of others says that we looked at it:** this digest, scanned on this day. Not that we wrote it.

## The registry is public

**Decided by the author.** kind and Kyverno read the images and their signatures with no password, and it is free. Nothing in them is secret: the code is public, Trivy looks for secrets and the CD stops on one, and the public log of Sigstore names each digest anyway.

**Private would have meant a password of the author's account** on this computer, in every node of kind and in Kyverno, and put again by a script in each namespace, which is born and dies with each run: the first secret of the shop, for nothing in AKS, where the images come from ACR.

**There was nothing to do for it.** GitHub's documentation says that a new package is born private. Those of the first run were born public and linked to the repository: the job pushed them with the token of this repository, which is public, and they took its visibility. Once public, a package of GitHub can't be made private again.

## Kyverno, asking for the signature

**A fourth policy, of another kind** ([`kind/lab/verify-images.yaml`](../../kind/lab/verify-images.yaml)): the other three look at the pod; this one goes to the registry for the signature of each of its images, checks the certificate against the keys of Sigstore, and the identity letter by letter. Like them, only in the namespaces with security, it refuses, and if Kyverno doesn't answer, the pod isn't created.

**For now, a lab.** In B and D only images signed from `main` could run, and they don't exist until this branch is merged. The next one puts the images of the registry in the six scenarios of kind (all of them, so that the four keep running the same digest) and the policy in B and D, and repeats the measure.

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

**For the next branch:** istiod has to add the proxy from our registry (the same digest, our copy), and the scenarios have to name the images of the shop and of others in it.

## Lessons

1. **A signature is a promise about a moment, by one digest.** What it promises is written in the order of the job: signed last, and only if all passed.
2. **The boundary is who may sign, not who may push.** Pushing is open to any workflow of the repository; signing as `main`, only to one job, with nothing of others next to it.
3. **Asking for something of some images lets the others in.** The proxy isn't among the containers, nor in our registry.
4. **A slow «yes» isn't a «no»,** but a deadline turns it into one.

## Pending

- **The images of the registry in the six scenarios of kind, and the policy in B and D,** with the measure repeated and the number of H4b divided by pods (next branch).
- **The Gateway with TLS in kind,** and `Secure` and HSTS in `frontend` behind it.
- **What needs the cluster,** prepared without Azure and checked in the second session: ACR instead of GHCR, the staging namespace with D, the approval, and the pull request with the digests ([ADR 0024](../adr/0024-the-images-reach-git-by-a-pull-request.md)).
- **A critical vulnerability with no fix** would stop the CD until there is one. If it happens, it is accepted with its reason in a file, as the findings of `kube-linter`.
