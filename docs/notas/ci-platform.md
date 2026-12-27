# The CI of everything else

The second half of Task 6. The first one ([ci.md](ci.md)) says whether each service is still fine on its own. This one, whether they are fine together, what is known of their images, and whether what is deployed in the cluster would be accepted there, all without a cluster. Here, what can be known that way and what can't, what a CI does with vulnerabilities, which appear without anybody changing anything, and where each tool is green without having looked. The decisions are in ADR [0015](../adr/0015-what-blocks-a-pull-request.md), [0016](../adr/0016-the-manifests-without-a-cluster.md) and [0038](../adr/0038-the-tools-check-and-sign.md), which on 27 December 2026 changed a long script of checks for a short one that calls each tool; how to run it, in [`ci/README.md`](../../ci/README.md).

## How it is organized

Two more jobs, next to the ten of the services, in the same workflow and with the same last check:

- **`shop`** builds the ten production images, tries the whole shop with them, and scans them.
- **`platform`** checks the manifests, Terraform, the experiment and the workflows: a short script, [`ci/check.sh`](../../ci/check.sh), that calls each tool and stops at the first that says no.

**The images are built once, in one machine.** If one job tried them and another one scanned its own, what was tried wouldn't be what was scanned, and it would be paid for twice. Ten machines, one for each image, take less (55 s the slowest one, against 96 s for the ten in one), but then 260 MB have to go from them to whoever tries them, and the machines are more than the 20 that GitHub gives at once. `e2e/compose.yaml` says how they are built, and the CD will build them with it, under the name of its registry.

**Every tool is in one image,** [`ci/Dockerfile`](../../ci/Dockerfile), each one fixed by its digest, a fingerprint of its content. The machine of GitHub brings its own `kubectl`, Helm and Kustomize, which aren't ours (that day, kubectl 1.37 for a cluster of 1.36) and change without a word. Helm is the version that Argo CD has inside. The same command gives the same answer on any machine with Docker.

**It isn't a habit, it has happened:** in March 2026, with the credentials of its authors, somebody [moved almost every tag of the action of Trivy](https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23) to a version that stole the secrets of whoever used it, and some days later there were bad images of Trivy too. A tag can be moved, and a digest can't.

## What blocks and what informs

**What only the pull request can change blocks. What changes by itself informs.** An image that can't be built, a purchase that fails or a field that doesn't exist are there because somebody has just put them there. A vulnerability is published on a Tuesday about code that nobody has touched: blocking for it would stop whoever opened a pull request that Tuesday, and people learn to go round a CI like that.

That day, the images of the repository had no known vulnerability. Those of the author's machine, built from the same code a week before, had up to 17 each. Nobody had done anything: Alpine had published new packages, and building again takes them. **The cure of most of them is to build again,** and that is why the CD will look again, and will refuse an image with a critical one: there it is decided whether that image goes out, now.

Two tools, because they answer different things:

- **Trivy** reads the list of packages that an image has and compares their versions with a list of known vulnerabilities, which it downloads each day. It says: this is inside.
- **`govulncheck`** reads the Go code, and only tells of those that it can reach. It says: and you call it.

**What Trivy can't see.** It only knows what is in a list of packages. Python, Node and Java are copied into the images as files, with no list: a vulnerability of the language itself doesn't show (that of Go does, because Go writes its version in each binary). Who tells of those is whoever updates the base image. `cartservice` was worse: .NET makes a single file with its libraries inside, and Trivy saw none of them and said that there was nothing. The list of what goes into that file is in the stage that builds it, and since 27 December 2026 the image carries it, where Trivy finds it.

## What can be known of Kubernetes without a cluster

A manifest is a text until the API server reads it. A good part of what it would say can be known before:

| What | With what | What it says |
|---|---|---|
| It renders, and each change reaches its objects and no others | `kubectl kustomize` and the lists `holds` of [`check.sh`](../../ci/check.sh) | Each scenario holds what its factors say, and nothing else |
| Each field exists, and has a value of its type | `kubeconform`, with the schema of each kind | What `kubectl apply` would refuse because of how it is written |
| No known bad practice | `kube-linter` | What works and shouldn't be so: no limits, too many privileges |
| Kyverno would let each pod in | Its command line, with our own policies | What it would say in B and D, and nothing in the others |
| What Argo CD reads is right | Helm, over [`argocd/`](../../argocd) | Its applications render, in kind and in AKS, and each field of them exists |
| Prometheus could read the rules | `promtool` | Their syntax |

**The kinds that aren't of Kubernetes come from a public catalog** ([CRDs-catalog](https://github.com/datreeio/CRDs-catalog)), by the commit that was looked at. The tool knows the kinds of Kubernetes, and none of those of Istio, Kyverno, Prometheus and Argo CD. It has an option to ignore what it doesn't know, which is what most examples use, and with it 14 of the 64 objects of scenario B would be given as good without being looked at: all of its mesh. Only the two experiments of Chaos Mesh, which the catalog doesn't have, are skipped, by their name. Before, the schemas were taken from the chart of each tool, with its exact version: more exact, and more code of ours.

**And what only a cluster can say:**

- **The rules that a schema can't write.** In Istio, a deadline of `1x` is a text like any other. The API server refuses it when it is applied, and Argo CD shows it, so at least it isn't silent.
- **What Helm takes without a word:** a value of a chart that is misspelled does nothing. And that an application of Argo CD stays within its project, which Argo CD says itself.
- **Pod Security, the quota and the `LimitRange`,** which are programs inside the API server. The linter sees most of what the first one asks for, and not all.
- **What each tool does with the settings that its chart passes on as they are:** those of the mesh and of Grafana.
- **Whether it fits and where it goes:** the CPU of the nodes, the pools, the spread of the replicas.
- **Whether it works:** that a NetworkPolicy lets through what it should, that the proxy of each pod gets its certificate, that a probe answers in time. That is what `kind` and the Job of `e2e/` are for.

**kube-linter marks things that are done on purpose:** the shop without limits in A and C is the experiment. So the check of the limits is left out in those scenarios, and only there: in B and D a service without limits is a finding, and stops the pull request. The other one that is left out, in all of them, is the anti-affinity: the replicas are spread in another way, that the linter doesn't count (fault 10).

**Kubevious,** the validator inherited from Google, goes. It only saw the base, not the scenarios, it has published nothing since March 2025, and given a Service that points to a port where nobody listens, it said that everything was right.

## The shop, tried on an empty machine

`e2e/run.sh` already knew how to start the shop and buy in it. It needed three things:

- **To use the images that are there** (`BUILD=0`), so that what is tried is what is scanned.
- **The logs of the services, when it fails.** It deleted everything at the end, also then, and with it the only explanation. Now they are kept, and the pull request has them as a file to download.
- **To fail when a test breaks halfway.** It didn't, and this was the worst find of the block: k6 writes the exception in its log and ends with 0. The checks that it didn't get to aren't failed ones, they just aren't. A `smoke.js` with an error in its second step bought nothing and was green. Now breaking is one more check, which fails and says why.

It also runs, once, the load and the witness of the campaign: nothing executed them outside of the cluster, and a mistake in them would have shown there.

## Where it would be green without having looked

Each one was provoked, over a copy of the repository or in pull requests that were closed without merging. On 27 December 2026, with the short script, 16 again: it noticed them all.

| What happens | What it would say | Who notices |
|---|---|---|
| Trivy finds critical vulnerabilities | Exit code 0 | It is told to end with 1 |
| Trivy can't download its list | Nothing found, if nobody looks at how it ended | The script stops there, in red and with the reason |
| The libraries of an image aren't in any list | Nothing found | It has to have seen some package. That it saw all of them, whoever changes a Dockerfile looks |
| `govulncheck` in a local build, a week later | The answer of last week: the code hasn't changed, so Docker doesn't run it again | `--no-cache-filter`. In the CI each machine starts empty |
| A test of the shop that breaks halfway | Passed | Breaking is a check that fails |
| A patch of Kustomize that reaches nobody | It renders | The lists `holds`, or `kube-linter` |
| A kind without a schema | Skipped, if it is told to ignore them | It isn't: it is an error, but for the two of Chaos Mesh |
| A policy that accepts everything, only warns, or lets in when Kyverno is down | Every pod gets in | A bad pod has to be refused by the three, and the three have to say `Deny` and `Fail` |
| A job that isn't in the `needs` of the last check | It runs, in red, and the pull request can be merged | Nobody: a comment in the workflow says it |

**Some have nobody to notice them, by the author's decision** ([ADR 0038](../adr/0038-the-tools-check-and-sign.md)): a value of a chart that is misspelled, a query about a metric that Prometheus doesn't keep (fault 33), a job that nobody waits for, a file that no `kustomization.yaml` names. A script of ours looked at each of them; in 134 runs of the CI, the only ones that it found were put there to try it.

**One thing fails loudly on purpose.** The charts and the schemas come from places that aren't ours, and one of them may refuse a download. Then it blocks. It is the opposite of Trivy, with a reason: there a pull request that changes nothing about it would stop, and here they are kept in the cache of GitHub, so only a pull request that changes a version needs the download.

## What it takes

| | |
|---|---|
| The whole CI, before | 57 to 83 s |
| The whole CI, now | 137 to 145 s |
| The same, when the dependencies change and there is no cache | 3.5 to 4.5 min |
| `shop` | 125 s: 47 of building, 15 of trying and 37 of scanning |
| `platform` | 50 to 60 s; `check.sh`, since 27 December 2026, ~15 s on the computer of the author |

- **Building is the slowest,** and the only place where a cache pays for itself. It takes it from 110 to 50 or 60 s, less the 15 that it costs: the four services in Go compile the same libraries, and `adservice` downloads from a place that sometimes refuses it, which here would block the pull request.
- **The list of vulnerabilities isn't kept.** It takes 17 s, and what it is worth is being of today.
- **Docker's layers aren't either.** In `cartservice`, the step that downloads its libraries leaves them outside of its layer: with the layer kept and that folder gone, the build fails, as it did in the author's machine.
- **They take 0.7 GB in all,** of the 10 that GitHub gives.

## Four lessons

1. **Whoever says "nothing" has to prove that they looked.** A number that has to match, something that has to be found, something that has to be refused: any of them will do.
2. **"I found something" and "I couldn't look" aren't the same failure,** and a tool that uses the same code for both leaves it to whoever calls it.
3. **An exception is a place where the next fault hides.** It goes by name, and only where it is needed: the limits, in the scenarios without them.
4. **A check is tried by breaking what it checks.** Four of the first 29 breakages, nobody noticed. And a check that only ever finds what was put there to try it may cost more than it gives.

## Pending

- **What each version of a tool needs by hand.** Nothing updates `ci/Dockerfile`, as nothing updates the actions (Renovate isn't installed, [ci.md](ci.md)). The version of `kubectl` follows the cluster, that of Helm follows Argo CD and that of the policies follows Kyverno.
- **The render of AKS,** with the component of its images, when it exists (Task 10).
- **Terraform** is in `platform` too (done): what it checks, and what that is worth, in [terraform.md](terraform.md#what-can-be-known-without-creating-anything).
