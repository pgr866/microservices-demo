# Context and roadmap

What whoever goes on with the work needs, person or AI agent: what this is, how to work here, where everything is told and what is left. What is decided isn't discussed again without a new reason. The detail is in [`docs/`](docs) and in the README of each folder: read only what the task needs.

## The project

**A master's thesis:** *Evaluation of security and resilience in microservices orchestration: an experimental analysis of performance, isolation and fault recovery with Kubernetes*.

**The author's own aim: to learn Kubernetes in depth.** The academic aim is that of the title, and the experiment is the vehicle: each concept is studied, broken on purpose and measured.

**The system under test:** a fork of [Google's Online Boutique](https://github.com/GoogleCloudPlatform/microservices-demo): 10 microservices in 5 languages. It is measured in four scenarios: **A**, the base; **B**, with security; **C**, with resilience; **D**, with both.

**The stack:** Azure (AKS), Terraform, GitHub Actions (OIDC), Argo CD, Kubernetes + Cilium, Istio, `kind`, Kustomize, Kyverno, Chaos Mesh, Prometheus, Grafana, k6, Trivy, cosign.

**The limits:** 3 months almost full time and **$91 of Azure** (about 83 €; Azure for Students, they expire on 12 November 2027), with 6 CPUs per region and 4 per family of machines, which can't be raised (no moving to pay-as-you-go: it would take away the brake on the spending). 90 % of the work is in `kind`, free; Azure is only for checking the infrastructure and for the campaign.

## How to work here

1. **By hand first, then with tools.**
2. **Learn by breaking:** each topic ends in a fault that is provoked and diagnosed, in the [catalog](docs/fault-catalog.md).
3. **Each topic is written:** a short note in [`docs/notes/`](docs/notes/README.md) (what it is, how it fails, how it is measured). They are the base of the thesis.
4. **CI, CD and Terraform aren't cut.**
5. **Decisions go in [ADRs](docs/adr/README.md),** with the reason.
6. **Commits without co-authorship:** no `Co-Authored-By` line nor any other attribution, without having to be reminded.
7. **What is in the repository, the author has to be able to explain.** If it isn't worth understanding, it shouldn't be there.
8. **Everything is in English but the `README.es.md`.** Each one says the same as the `README.md` next to it: a change goes into both.
9. **If something that is measured changes,** the short plan (`campaign/lab/short.toml`, ~23 min) or the whole pilot is repeated in `kind` first.
10. **After each phase,** `e2e/run.sh` passes and the overlay deploys the 10 services. No workflow or document names a file that is gone.

### Branches

One per block of work, from `main`, merged by PR with a *merge commit*. `main` takes no direct commits and no exceptions, and asks for the check `ci`. **Whoever opens the branch takes it to the end:**

1. push and PR with `gh -R pgr866/microservices-demo` (it is a fork, and `gh` points at Google's by default), title and description in English, ~6 bullets;
2. wait until Actions is green, and fix it in the branch if it fails;
3. *merge commit* with the default message, and update the local `main`;
4. leave Argo CD reading `main` (`kind/up.sh`) and check that everything stays healthy;
5. only then, delete the branch on GitHub and locally.

- **What runs the CD when it is merged:** `src/`, `e2e/`, `cd.yaml` and four files of `ci/`. It opens a PR with new digests, and merging that one is deploying.
- **GitHub may pause the workflows of a fork that uses Actions a lot,** without any error (it happened on 5 December 2026): the PR stays waiting. They are turned on again in the page of Actions. Group the pushes.

## Where everything is

| To know | Read |
|---|---|
| What is measured, with which factors, hypotheses and method, and the numbers that are fixed | [`docs/experiment.md`](docs/experiment.md) |
| The rules to change a service, and how the shop behaves | [`docs/services.md`](docs/services.md) |
| What is decided in each piece of the platform (tasks 4 to 14), what fits in AKS and what it costs | [`docs/platform.md`](docs/platform.md) |
| The limitations for the thesis, what is optional and **what was discarded** | [`docs/scope.md`](docs/scope.md) |
| Why each thing was decided | [`docs/adr/`](docs/adr/README.md) |
| What each topic is, how it fails and how it is measured | [`docs/notes/`](docs/notes/README.md) |
| Every fault provoked on purpose: how, what the user saw, how to notice it and how it was fixed. «Fault 20» is its number there | [`docs/fault-catalog.md`](docs/fault-catalog.md) |
| How to run and develop the shop on this computer | The [main README](README.md#quickstart) |
| How to use each piece, with its commands | The README of its folder, in the order of the [main README](README.md#where-to-start-reading) |

## State

| Task | State | Notes |
|---|---|---|
| 1-3. The services and their tests | ✅ Code frozen | [`services.md`](docs/services.md) |
| 4. Kubernetes in `kind`, topic by topic | ✅ | `workloads` to `mesh-security`, faults 1-24 |
| 5 and 7. Terraform | ✅ | `terraform`, `azure-session` |
| 6. CI | ✅ | `ci`, `ci-platform` |
| 8. Scenarios (Kustomize) | ✅ | `kustomize`, `scenarios` |
| 9. Probes and autoscaling | ✅ | `autoscaling` |
| 10. CD | ✅ | `cd` |
| 11. Pipeline of the infrastructure | ✅ | `terraform` |
| 12. Experiment and analysis | 🔄 The campaign is missing | `load`, `chaos`, `isolation`, `pilot`, `analysis`, `experiment` |
| 13. Argo CD | ✅ | `argocd` |
| 14. Observability | ✅ | `observability` |

**Now: the campaign** (step 6).

### The order (decided): nothing is developed in Azure, it is checked

1. ✅ Everything that can be done locally.
2. ✅ **Azure session 1** (5 December 2026, 56 min of machines, ~0.52 €): the network, the mesh, the policies, Chaos Mesh and the metrics work on the managed Cilium. Plan B (the Istio of AKS) isn't needed.
3. ✅ **The deep review** (28 December 2026, [PR 75](https://github.com/pgr866/microservices-demo/pull/75)): the project was gone over folder by folder and what wasn't needed was taken out. The services (`src/`) don't go in, they had been reviewed before. Something is changed only with a reason.
4. ✅ **The READMEs,** in Spanish and in English, in the main folders and in the subfolders where there is something to explain, not in all of them (decided by the author). The author is going over them.
5. ✅ **Azure session 2** (29 December 2026, 4 h 11 min of machines, ~1.70 €): GitHub creates and destroys, the rate and the limits, production, the staging and a short round ([how it went](docs/notes/azure-session.md#the-second-session)).
6. **The campaign,** two sessions on different days, without touching anything. Before it, the `git tag`.

The thesis document and its defence are the author's own work: they aren't tasks of this list.

### Before the campaign

- The `git tag`.
- See what Azure reserves on each machine, which changes by itself (300m now, 240 in session 1), and put it in `ci/check.sh`.
- Merge nothing into `main` while it measures.

### If time runs short

It gives way in this order (never CI, CD or Terraform, nor the circuit breaker, which is a requirement of the thesis, nor the 5 rounds): the fault catalog, only qualitative → `AuthorizationPolicy` → the factorial, reduced to A against D → A0 → what is optional.

---

The long version of this document, in Spanish and with the history of each task, is in git: [commit `ee2300a8`](https://github.com/pgr866/microservices-demo/blob/ee2300a8/AGENTS.md).
