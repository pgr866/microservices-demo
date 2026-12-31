# What is decided in the platform

The decisions of each task, from 4 to 14, that have to be known before touching it. How to use each piece is in the README of its folder; why it is so, in the [ADRs](adr/README.md) and the [notes](notes/README.md).

## Task 4: Kubernetes in `kind`

- **The versions of AKS, not the latest** (ADR 0001): Kubernetes 1.36.4, Cilium 1.19 without kube-proxy, Istio 1.32 by Helm (not the add-on of AKS). `kind/up.sh` creates the whole cluster: 1 control plane and 4 workers in three pools (`sistema`, `carga` and two `app`).
- **Istio with native sidecars and `istio-cni`** (without it, Pod Security refuses the pods, fault 17). The proxy reserves 20m and 64 MiB, with a limit of 1 CPU, the same in the 4.
- **Kyverno 1.20:** `ValidatingPolicy`, because it no longer applies the `ClusterPolicy` ones. Scaling it to 0 deletes its webhooks and turns everything off: never during the campaign.
- **Not to be touched:** the limit of gRPC calls (fault 5) and the memory of the JVM of `adservice`.

## Tasks 5 and 7: Terraform

- **Three folders, each with its state** (ADR 0018): `budget`, `cluster` and `argocd`; and the bootstrap, `terraform/bootstrap.sh`, which creates the storage of the state, the identity of GitHub and the permissions.
- **Spain Central,** with Belgium Central in reserve; the three machines, in the same zone. What the account can't have is refused in the plan (`limits.tf`).
- **Nothing changes by itself:** the version of Kubernetes with its patch, and the updates of Azure, off.
- **Argo CD is installed in its folder and goes with the cluster** (ADR 0039). What changes in AKS comes in with a parameter, `aks`, and `values/aks/`.
- **No identifier of the account in git** (the CI looks at it). The plan can be seen in a public log of GitHub; an error of a locked state shows the user and the computer that have it.
- **Before creating, look at the two-factor authentication:** without it you can create and not delete. And the laptop, open and plugged in: with the lid closed, the safety net doesn't go off.

### What fits in AKS

Of the 1,900m that each machine gives: on the fullest one of the shop, 1,830 with D and the neighbor (`ci/check.sh` adds it up); on that of the tools, ~1,690 with the load and the witness. **70m are left per machine of the shop, and ~210 on the other.** Production reserves 2,690 of the 3,160m free between the two of the shop, and the staging, 330.

### Budget

Three machines, the 6 CPUs that there are: two `D2ds_v4` for the shop and one `E2ds_v4` for the rest. With the load balancer, **0.40 €/h** (in Belgium Central, the reserve, 8 % more).

| Item | Estimate |
|---|---|
| Session 1, done | ~0.52 € |
| Session 2, done | ~1.70 € |
| Campaign (~20 h of machines in two sessions) | ~8 € |
| Margin | ~70 € |

**It is destroyed between sessions:** left on it would be ~290 €/month. Only the storage of the state and the spending alert stay, which arrives 8-24 h late: what stops the spending is the limit of the account. If the budget runs out, the campaign is repeated in `kind` and it is said as a limitation.

## Task 6: CI

- **Everything in `ci.yaml`,** with actions pinned by SHA or a single Docker command, and without a cache of what is compiled (ADR 0035 and 0042). Four jobs (the 10 services, `shop`, `platform` and `analysis`) and a final check, `ci`: a new job goes in its `needs`, or it blocks nothing.
- **They block:** the tests, the coverage, the data races, the whole shop and everything in `platform`. **They inform:** linter, format, Trivy and `govulncheck`.
- **`ci/check.sh`** calls each tool and stops at the first one that says no. A new scenario goes in its lists `holds`.
- **Nobody updates the pinned versions automatically:** it is done by hand. A third-party image that runs in B and D is changed in two PRs: first the copy (`ci/mirrors.txt`), which the CD keeps in `others/` and signs once, and then whoever uses it. Redis 8.12.2 (28 December 2026) has 9 high vulnerabilities, all of BusyBox.

## Task 8: Scenarios (Kustomize)

- **Components** `mesh`, `chaos`, `security` and `resilience` over a common base, which also carries the images (`images-ghcr`). An overlay per scenario, each one creates its namespace. Two aren't measured: `production` and `staging`.
- **Rules** ([why](../kustomize/README.md)): no label in the selectors; no name of a namespace inside an object (fault 28); the patches name their object; the scenarios never set images; nobody writes a scenario with `replace`, `edit` or `set` (fault 31).

## Task 9: Probes and autoscaling

- `timeoutSeconds: 3` in the probes of `cartservice` and `adservice`, in the base; the `startupProbe`, in the resilience (fault 2).
- The autoscaler looks at the CPU of the app and not at that of the pod: the proxy uses more (fault 71). In production, git doesn't say how many pods `frontend` has: that way Argo CD doesn't fight with it (fault 72).

## Task 10: CD

- **When something that goes into an image is merged into `main`,** `cd.yaml` builds the 10, tests the shop with them, pushes them to the registry of GitHub with the third-party ones that run in B and D, scans them and **signs all of them or none** (`ci/publish.sh`, ADR 0023 and 0038). The signature is keyless, with the identity of the job, and only that of the workflow in `main` is good.
- **The CD opens a PR with the digests,** and merging it is approving the deployment (ADR 0024 and 0028). Its CI waits until the author presses «Approve workflows to run». Going back is reverting it.
- **`kind` and AKS run the same images,** from the registry of GitHub (ADR 0027).
- **Production** (ADR 0040): a scenario of its own, `boutique-production`, with every measure in use: what D has without Chaos Mesh, the public entrance with TLS (a Gateway of Istio, ADR 0026), the autoscaler and a circuit breaker for each service. It follows `main` by itself. There is one only if it is asked for ([one command](../argocd/README.md#production)), and the campaign refuses to measure with it.
- **The staging,** by hand and in a session (`staging.yaml`, ADR 0030 and 0039): B with the images of that PR, its tests, and it is deleted.
- **A critical vulnerability without a fix** would stop the CD: if it happens, it is accepted with its reason in a file.

## Task 11: Pipeline of the infrastructure

`infra.yaml`, by hand: `plan`, `create` and `destroy`, with plain Terraform (ADR 0039). Two approvals to create and one to destroy. Both things, really done on 29 December 2026. GitHub gets in without a password: Azure believes what a job of the `azure` environment signs, which only admits `main` and asks for approval. Those two rules are GitHub's: if someone takes them away, Azure goes on opening. It can't say that nothing is left: that is looked at with `az resource list`.

## Task 12: Experiment

- **`campaign/campaign.py run <plan>`** does the whole campaign, or what is missing: it deploys each scenario from scratch, launches `k6/run.sh`, deletes it, exports from Prometheus and says whether it is valid (ADR 0036). `analysis/run.sh` gives the report.
- **The faults,** `chaos/inject.py` (E2 and E2b) and `isolation/e3.py` (E3): they create them, write down when and what happened, and delete them (ADR 0041).
- **One commit per campaign,** and its plan, `campaign/campaign.toml`.
- Before measuring in `kind` for long, restart its API server, which grows with each deployment ([`kind/README.md`](../kind/README.md#before-measuring)).

## Task 13: Argo CD

- **The tools follow git by themselves; the scenarios don't** (ADR 0008): they are brought up and deleted with `argocd/scenario.py`.
- **`Synced` and `Healthy` don't say that the shop works** (faults 43 and 48): that is why `scenario.py check` exists.
- **The revision is written in a single place:** in git always `main`; in the cluster, the branch being tried or the tag of the campaign.
- **Taking a scenario off the list would take its shop away** (fault 46): the `ApplicationSet` can't delete.

## Task 14: Observability

- **Without instrumenting the code:** everything comes from the kubelet, the proxies, Cilium, Kyverno, `istiod` and k6.
- **The queries are *recording rules*** ([`observability/rules.yaml`](../observability/rules.yaml)). The three metrics of our own, a requirement of the thesis: seconds until a pod is ready (ADR 0002), periods throttled by the limit (ADR 0003) and replicas ejected (ADR 0004).
- **Prometheus only keeps what something reads.** A new query needs its metric in the lists of `values/prometheus-values.yaml`, or it comes out empty without any error (fault 33).
- The rules of the API server don't exist: in AKS they are two copies, and their counters jump (fault 59).
