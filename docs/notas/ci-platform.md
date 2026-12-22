# The CI of everything else

The second half of Task 6. The first one ([ci.md](ci.md)) says whether each service is still fine on its own. This one, whether they are fine together, what is known of their images, and whether what is deployed in the cluster would be accepted there, all without a cluster. Here, what can be known that way and what can't, what a CI does with vulnerabilities, which appear without anybody changing anything, and where each tool is green without having looked. The decisions are in ADR [0015](../adr/0015-what-blocks-a-pull-request.md) and [0016](../adr/0016-the-manifests-without-a-cluster.md); how to run it, in [`ci/README.md`](../../ci/README.md).

## How it is organized

Two more jobs, next to the ten of the services, in the same workflow and with the same last check:

- **`shop`** builds the ten production images, tries the whole shop with them, and scans them.
- **`platform`** checks the manifests, Argo CD, the experiment and the workflows, with eleven checks in one script.

**The images are built once, in one machine.** If one job tried them and another one scanned its own, what was tried wouldn't be what was scanned, and it would be paid for twice. Ten machines, one for each image, take less (55 s the slowest one, against 96 s for the ten in one), but then 260 MB have to go from them to whoever tries them, and the machines are more than the 20 that GitHub gives at once. `e2e/compose.yaml` says how they are built, and the CD will build them with it, under the name of its registry.

**Every tool is in one image,** [`ci/Dockerfile`](../../ci/Dockerfile), each one fixed by its digest, a fingerprint of its content. The machine of GitHub brings its own `kubectl`, Helm and Kustomize, which aren't ours (that day, kubectl 1.37 for a cluster of 1.36) and change without a word. Helm is the version that Argo CD has inside. The same command gives the same answer on any machine with Docker.

**It isn't a habit, it has happened:** in March 2026, with the credentials of its authors, somebody [moved almost every tag of the action of Trivy](https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23) to a version that stole the secrets of whoever used it, and some days later there were bad images of Trivy too. A tag can be moved, and a digest can't.

## What blocks and what informs

**What only the pull request can change blocks. What changes by itself informs.** An image that can't be built, a purchase that fails or a field that doesn't exist are there because somebody has just put them there. A vulnerability is published on a Tuesday about code that nobody has touched: blocking for it would stop whoever opened a pull request that Tuesday, and people learn to go round a CI like that.

That day, the images of the repository had no known vulnerability. Those of the author's machine, built from the same code a week before, had up to 17 each. Nobody had done anything: Alpine had published new packages, and building again takes them. **The cure of most of them is to build again,** and that is why the CD will look again, and will refuse an image with a critical one: there it is decided whether that image goes out, now.

Two tools, because they answer different things:

- **Trivy** reads the list of packages that an image has and compares their versions with a list of known vulnerabilities, which it downloads each day. It says: this is inside.
- **`govulncheck`** reads the Go code, and only tells of those that it can reach. It says: and you call it.

**What Trivy can't see.** It only knows what is in a list of packages. Python, Node and Java are copied into the images as files, with no list: a vulnerability of the language itself doesn't show (that of Go does, because Go writes its version in each binary). Who tells of those is whoever updates the base image. `cartservice` was worse: .NET makes a single file with its libraries inside, and Trivy saw none of them and said that there was nothing. The list of what goes into that file is in the stage that builds it, and from there it is given to Trivy, with .NET itself on it.

## What can be known of Kubernetes without a cluster

A manifest is a text until the API server reads it. A good part of what it would say can be known before:

| What | With what | What it says |
|---|---|---|
| It renders, and each change reaches its objects and no others | `kubectl kustomize` and the list `HOLDS` of [`checks.py`](../../ci/checks.py) | Each scenario holds what its factors say, and nothing else |
| Each port is one where somebody listens | The same script | Those of the Services, the NetworkPolicies and the addresses given to each service |
| Each field exists, and has a value of its type | `kubeconform`, with the schema of each kind | What `kubectl apply` would refuse because of how it is written |
| No known bad practice | `kube-linter` | What works and shouldn't be so: no limits, too many privileges |
| Kyverno would let each pod in | Its command line, with our own policies | What it would say in B and D, and nothing in the others |
| Argo CD could deploy it | Helm, and the files of its projects | Each chart renders with our values and gives the same twice; each application keeps within its limits |
| Prometheus could read the queries | `promtool` | Their syntax, and whether what they read is kept |

**The schemas are those of the versions that we install.** The tool knows the kinds of Kubernetes, and none of those of Istio, Kyverno, Chaos Mesh, Prometheus and Argo CD: each of them brings its own when it is installed, inside of its chart. So the charts are downloaded, with the versions written in `argocd/`, and their definitions become schemas. The tool has an option to ignore what it doesn't know, which is what most examples use, and with it 14 of the 64 objects of scenario B would have been given as good without being looked at: all of its mesh.

**And what only a cluster can say:**

- **The rules that a schema can't write.** In Istio, a deadline of `1x` is a text like any other. The API server refuses it when it is applied, and Argo CD shows it, so at least it isn't silent.
- **Pod Security, the quota and the `LimitRange`,** which are programs inside the API server. The linter sees most of what the first one asks for, and not all.
- **What each tool does with the settings that its chart passes on as they are:** those of the mesh and of Grafana.
- **Whether it fits and where it goes:** the CPU of the nodes, the pools, the spread of the replicas.
- **Whether it works:** that a NetworkPolicy lets through what it should, that the proxy of each pod gets its certificate, that a probe answers in time. That is what `kind` and the Job of `e2e/` are for.

**kube-linter marks things that are done on purpose:** the shop without limits in A and C is the experiment. Its exceptions turn off a check, and would hide the next case too. So there are none. [`ci/kube-linter.toml`](../../ci/kube-linter.toml) says what it has to find in each scenario, how many, and why, and it fails with one more and with one less. It is the same idea as the finding left on purpose in each service: it finds nothing in B, so a check that always finds something is on, and that way "nothing" is never "I didn't look". It also compares the scenarios, for free: the 22 findings of limits that A has, B doesn't.

**Kubevious,** the validator inherited from Google, goes. It only saw the base, not the scenarios, it has published nothing since March 2025, and given a Service that points to a port where nobody listens, it said that everything was right.

## The shop, tried on an empty machine

`e2e/run.sh` already knew how to start the shop and buy in it. It needed three things:

- **To use the images that are there** (`BUILD=0`), and to write down which ones ran: the scanner checks that its own are the same.
- **The logs of the services, when it fails.** It deleted everything at the end, also then, and with it the only explanation. Now they are kept, and the pull request has them as a file to download.
- **To fail when a test breaks halfway.** It didn't, and this was the worst find of the block: k6 writes the exception in its log and ends with 0. The checks that it didn't get to aren't failed ones, they just aren't. A `smoke.js` with an error in its second step bought nothing and was green. Now breaking is one more check, which fails and says why.

It also runs, once, the load and the witness of the campaign: nothing executed them outside of the cluster, and a mistake in them would have shown there.

## Where it would be green without having looked

Each one was provoked, 34 of them over a copy of the repository and the others in pull requests that were closed without merging.

| What happens | What it would say | Who notices |
|---|---|---|
| Trivy finds critical vulnerabilities | Exit code 0 | It is told to end with 10 |
| Trivy can't download its list | The same 1 as with vulnerabilities, if it is told to fail with 1 | Anything but 0 and 10 is "not scanned", in yellow and with the reason |
| The libraries of an image aren't in any list | Nothing found | It has to have read packages of the system and libraries, at least one of each |
| `govulncheck` in a local build, a week later | The answer of last week: the code hasn't changed, so Docker doesn't run it again | `--no-cache-filter`. In the CI each machine starts empty |
| A test of the shop that breaks halfway | Passed | Breaking is a check that fails |
| A patch of Kustomize that reaches nobody | It renders | The list `HOLDS`, or `kube-linter` |
| A file that no `kustomization.yaml` names | Nothing: it is never applied | Every file has to be in one |
| A kind without a schema | Skipped, if it is told to ignore them | None can be skipped, and the count has to match |
| A policy of Kyverno for a label that nobody has | 0 failed | The number that passed has to be three for each pod of B and D |
| A policy that accepts everything, only warns, or lets in when Kyverno is down | Every pod gets in | A bad pod has to be refused by the three, and the three have to say `Deny` and `Fail` |
| A value of a chart that is misspelled | Helm takes it and does nothing with it | Each value has to be one that the chart has |
| A port of the Service in a NetworkPolicy | A valid number | It has to be one where the pod listens |
| A query about a metric that Prometheus doesn't keep | Empty, without an error (fault 33) | Each metric has to be on the list of its source |
| A linter that reads no file | No findings | What it has to find |
| A job that isn't in the `needs` of the last check | It runs, in red, and the pull request can be merged | The check `ci` of `ci/checks.py` reads the workflow, and fails |
| `continue-on-error` in a job, or a workflow apart | The same | The same |

The last check did notice the first job that nobody waited for, the one that was put there to try it. Until then, nobody would have.

**One thing fails loudly on purpose.** The charts and the schemas come from six places that aren't ours, and one of them may refuse a download. After three attempts, it blocks, and says that nobody has looked at it. It is the opposite of Trivy, with a reason: there a pull request that changes nothing about it would stop, and here the charts are kept in the cache of GitHub by their version, so only a pull request that changes one needs the download.

## What it takes

| | |
|---|---|
| The whole CI, before | 57 to 83 s |
| The whole CI, now | 137 to 145 s |
| The same, when the dependencies change and there is no cache | 3.5 to 4.5 min |
| `shop` | 125 s: 47 of building, 15 of trying and 37 of scanning |
| `platform` | 50 to 60 s |

- **Building is the slowest,** and the only place where a cache pays for itself. It takes it from 110 to 50 or 60 s, less the 15 that it costs: the four services in Go compile the same libraries, and `adservice` downloads from a place that sometimes refuses it, which here would block the pull request.
- **The list of vulnerabilities isn't kept.** It takes 17 s, and what it is worth is being of today.
- **Docker's layers aren't either.** In `cartservice`, the step that downloads its libraries leaves them outside of its layer: with the layer kept and that folder gone, the build fails, as it did in the author's machine.
- **They take 0.7 GB in all,** of the 10 that GitHub gives.

## Four lessons

1. **Whoever says "nothing" has to prove that they looked.** A number that has to match, something that has to be found, something that has to be refused: any of them will do.
2. **"I found something" and "I couldn't look" aren't the same failure,** and a tool that uses the same code for both leaves it to whoever calls it.
3. **An exception is a place where the next fault hides.** Written as what is expected, with how many, it still looks.
4. **A check is tried by breaking what it checks.** Four of the first 29 breakages, nobody noticed, and each of them is now a line of the table above.

## Pending

- **What each version of a tool needs by hand.** Nothing updates `ci/Dockerfile`, as nothing updates the actions (Renovate isn't installed, [ci.md](ci.md)). The version of `kubectl` follows the cluster, that of Helm follows Argo CD and that of the policies follows Kyverno.
- **The render of AKS,** with the component of its images, when it exists (Task 10).
- **Terraform** is in `platform` too (done): what it checks, and what that is worth, in [terraform.md](terraform.md#what-can-be-known-without-creating-anything).
