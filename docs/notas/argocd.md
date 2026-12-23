# GitOps: Argo CD

Task 13: that the cluster deploys what is in git, and only that. [Argo CD](https://argo-cd.readthedocs.io) in kind, the tools and the scenarios deployed from this repository, and a run with it working. Everything was done on the kind cluster on 2026-12-02, at 20 page loads a second, against a lab branch on GitHub since deleted. The faults provoked are in the [fault catalog](../fault-catalog.md) (43 to 48); the decision that shapes the rest, in [ADR 0008](../adr/0008-scenarios-deployed-on-request.md); the commands, in [`argocd/README.md`](../../argocd/README.md) and [`kind/README.md`](../../kind/README.md). This note keeps the model, the measurements and what they mean for the experiment.

## What it is

**GitOps.** What has to be in the cluster is written in git, and a program in the cluster makes it so. To change something one doesn't touch the cluster, but commits; what is deployed, who changed it and when is the history of git, and to go back is to revert a commit. The cluster goes and gets it: nobody outside needs the right to enter, which is why it also works in kind, where GitHub can't get to.

**Argo CD is a controller,** as that of the Deployments: it looks at what is wanted and at what there is, and acts on the difference. For a Deployment what is wanted is in the API; for Argo CD, in a repository. Its parts here: the controller, which compares and applies; the repo server, which clones git and renders Kustomize and Helm; the ApplicationSet controller; and a web page, which here only shows.

**An application** says which path of which repository goes in which namespace. **An app-of-apps** is one whose objects are other applications, so that applying one brings the rest. **An ApplicationSet** writes applications from a template and a list. **A project** is a list of limits: which repositories, which namespaces, which kinds.

**Two questions, two answers.** *Synced*: does the cluster have what git says? *Healthy*: does what there is work, as Kubernetes sees it (each Deployment with the replicas it wants)? An image that doesn't exist is Synced and not Healthy. And neither asks whether the shop answers.

**What it may do by itself.** Automated sync applies each new commit; `selfHeal` undoes what is changed by hand; `prune` deletes what leaves git. Each one is a choice, per application.

## What it sees and what it doesn't

Scenario A as one application with the three on, with the watch and the load running (fault 43):

| By hand | What Argo CD did | The user |
|---|---|---|
| `REQUEST_TIMEOUT` of `frontend`, which git says | Back in 0.7 s | One request |
| `LOG_LEVEL` in `frontend`, which git doesn't have | Nothing, ever: `Synced` and `Healthy` after ten syncs | Nothing |
| The catalog at 0 replicas; A doesn't write `replicas` | Nothing: `Synced` and `Healthy` | 503 for 68 s, until it was put back by hand |

It compares the fields that are in git, as `kubectl diff` does, and a field with no word in git may have any value. That answers two questions that were pending since Task 4:

- **A field added by hand, or that left git and stayed (fault 31): it doesn't see it.** With server-side apply, neither. `Replace=true` cleans it at the next sync, and nothing asks for one while the application is `Synced`. It isn't used: a scenario is deployed again before each run, which cleans everything.
- **Scaling to 0 the scenarios that aren't measured:** `selfHeal` would have undone it in C and D, which write two replicas, and ignored it in A and B. They aren't scaled: they don't exist (ADR 0008).

**A commit arrives by itself in up to 3 min** (183 s the first time), when Argo CD asks git. What bad ones did (fault 44): one that can't be rendered, nothing at all; an image that doesn't exist, a rollout that doesn't go on, with the old pod serving; a line forgotten in a list, the service deleted and the shop down, `Synced` and `Healthy`; one refused halfway, the shop down, and the commit that fixed it waiting 4 min 45 s for the retries of the bad one to run out (322 s of 503; with `refresh` in the retries, 34 s).

**Without GitHub,** what is deployed stays: the applications turn to `Unknown`, and `selfHeal` still put back a field, from what it had already read.

## How it is used here (decided)

**The tools follow git by themselves,** the three on: Prometheus and Grafana with `observability/`, Chaos Mesh and k6's namespace, also at rest; and in a session, Istio, Kyverno and its policies (since 23 December 2026, these are always there too, and there are no sessions to open and close). The same charts, versions and values (`values/`) as before, which are those that will go to AKS. Argo CD adopted Prometheus, Chaos Mesh and k6 as Helm and `kubectl` had left them, without restarting a pod.

**The scenarios wait to be asked for** (ADR 0008): the ApplicationSet lists the six, and `scenario.py up` deploys one, from scratch and at the latest commit. Nothing follows git in the middle of a run.

**Except the one that plays production, when a session asks for one** (Task 10, [ADR 0029](../adr/0029-the-cd-with-the-cluster.md) and [0030](../adr/0030-the-staging-and-the-way-into-the-cluster.md)): a patch of the template of the ApplicationSet gives it alone the automated sync, and the campaign refuses to measure while there is one. None by default. And the staging of the CD is one more element of the list, deployed only when its job asks for it.

**One line says the revision.** In git, always `main`. In the cluster, the branch that is being tried, or the tag of the campaign. The two applications that hold the rest pass theirs on to them, which is why each is a small Helm chart.

**In the order they need.** The waves of an application wait until the ones before are healthy; for an application inside another, Argo CD has no opinion unless it is given one, and the one in its documentation, that of its objects, wasn't enough: an application was healthy while its sync was still running, and Kyverno's policies went before Kyverno was done. Now it counts as healthy once it is synced too. A session is up in 2 to 4 min, much of it the API server taking in 37 new kinds of objects.

**What is rendered twice has to come out the same.** Each commit renders every chart again, and the one of Chaos Mesh makes up its certificates each time: a commit that only touched a text restarted it. Grafana would have too, for its password. And Argo CD undid for ever, every few minutes, something that it writes itself in the application of Kyverno. All three quiet (fault 45): afterwards, no sync in 7 min.

## How far it reaches

Its ServiceAccount may do anything in the cluster, since it installs roles, webhooks and kinds of objects. What limits it, and what each limit is worth:

- **Projects:** the shop may only write in `boutique-*` and nothing for the whole cluster; each tool, in its namespace; the default project, nothing. An application of another repository, or for the namespace of the shop by hand, was refused, and so was, whole, an overlay that made `frontend` admin of the cluster. But it is Argo CD that keeps to them.
- **The projects aren't in what it deploys,** or a commit could widen them.
- **The page can't change anything:** no admin, a read-only role, and no right to write in the API server, which that one does enforce.
- **Who may push to `main`** decides what is in the cluster. That is the real limit, and it is outside it: a protected branch, with the checks of CI.

It goes to the limitations of the thesis, with Chaos Mesh's.

## Prometheus, lighter

Deploying a scenario for each run was going to fill the memory of Prometheus: the series of a pod stay in it two or three hours after the pod is gone, and eight deployments in two hours took it to ~1 GiB of 1.5. Most of those series were read by no one. Now each source has a list of what to keep (`values/prometheus-values.yaml`, `observability/monitors.yaml`):

| | Before | Now |
|---|---|---|
| Scenario C under load, series | 23,200 | 2,500 |
| The cluster at rest, series | ~11,000 | ~1,500 |

Checked with the same run (E2b in C) before and after: the 24 rules gave the same series, no query of the dashboards came back empty, and the failures in the CSV were those of k6, 65 of 65 and 50 of 50. The price: a new query needs its metric in the list, or it comes back empty (fault 33).

## How it fails

| Event | What happened | Why |
|---|---|---|
| The catalog at 0, in A (fault 43) | `Synced`, `Healthy`, and 503 for 68 s | Git doesn't say how many, and a Deployment that wants none has them all |
| A Service that asks for a load balancer, in kind (fault 43) | Never healthy, with everything running | The address never comes |
| A line forgotten in a list (fault 44) | The service deleted, 503 for 49 s, `Synced` and `Healthy` | It is what git said |
| A commit refused halfway (fault 44) | 503 for 322 s, with the fix in git since second 30 | The retries of the bad one come first |
| A commit of text (fault 45) | Chaos Mesh restarted | Its chart never renders the same twice |
| Kyverno's application (fault 45) | A sync every few minutes, for ever | Argo CD undoing what Argo CD writes |
| A scenario out of the list (fault 46) | Its namespace gone in 30 s, and what was in it and not in git | The Namespace is one of its objects |
| A script of k6 applied by hand (fault 47) | Gone in 3 s | `selfHeal` |
| A scenario before `istiod` (fault 48) | 21 pods without proxy, `Synced` and `Healthy`, and faster than the real one | The proxy is only added as a pod is created |
| A session moved to another branch at the same commit (fault 65) | `Synced`, and what it holds reading the branch before | Argo CD keeps what it renders by commit; the name of the branch isn't in the key |

Four lessons come out of it:

1. **`Synced` and `Healthy` are about the objects, not about the shop.** What isn't in git isn't compared, and a shop with nothing to run is in perfect health. A run needs its own check.
2. **What fixes by itself also breaks by itself.** The same mechanism that puts back a field deletes a service when a line is missing, and would deploy a commit in the middle of a measurement.
3. **Git is what is deployed, so a commit is a deployment,** also one that only touches a text.
4. **The order isn't in the files.** Each scenario is right on its own; what it needs has to be there before, and nothing in it says whether it was.

## What it costs

~200 MiB with nothing to deploy, and 600 to 690 with every tool and the six scenarios. Two thirds of it is the controller, which keeps in memory each object it may have to compare: the definitions (CRDs) of the tools, ~30 MB of text, above all. During a run, 0.035 CPU on average, at most 0.14, of the ~4 that everything took. With it, Kyverno and two scenarios under load, the host had ~2 GiB available of its 13.6: two at a time still fit, no more.

**What nearly spoiled the validation wasn't Argo CD, but the API server.** The first time, with A and C at once, the new pod took 8 and 9 s to be ready, twice as long as in the block before, and the median page went from 28 to 50 ms, with every check passed. The machine was out of memory: after four sessions started and stopped in an hour, each with its 37 kinds of objects created and deleted, the API server had gone from ~1.1 to ~2.4 GiB. The first suspect, Argo CD watching every kind there is, only adds ~60 MiB (measured with a fresh API server, without it and with it: 993 and 1,059 MiB). Restarted, it came back to ~1 GiB, and the numbers to theirs. In AKS the API server runs apart; in kind, before measuring, it is worth looking at the memory that is left.

## The validation in kind

The runs of Task 12 again, each scenario deployed by Argo CD from scratch (`scenario.py up`), next to what the [block before](chaos.md) measured with `kubectl apply -k`:

| | New pod ready | The witness served again | Purchases that failed | Before |
|---|---|---|---|---|
| E2, A alone | 4 s | 4.7 s | 9 | 3-4 s, 3.9-4.4 s, 7-8 |
| E2, A, with C at once | 5 s | 5.7 s | 11 | |
| E2, C, with A at once | 6 s | 0 s, never noticed | 0 | 5 s, 0 s, 0 |
| E2b, C, with C′ at once | | 0 s after its end | 10.6 % of 180 | 8-12 % |
| E2b, C′, with C at once | | 25 s after its end | 80.0 % of 180 | 81-83 %, 17-19 s |

Alone, A gives the numbers of before; next to another scenario, a second more, which is why the campaign measures one at a time. The failures of the load and of the witness were the same in the summary of k6 and in the CSV of `observability/export.py`, in the four runs of two at once: 112 and 11, 0 and 0, 35 and 19, 798 and 183.

**Argo CD touched nothing while they ran:** no sync in any of the runs, only comparisons (67 in 6 min, of 17 applications), and 0.035 CPU. After each, the scenario was what git says at the same commit: the pod that replaced the killed one had its proxy, no Deployment had changed, and the annotation of Chaos Mesh and its `podnetworkchaos` objects were as they should, since Argo CD didn't create the second and doesn't look at that kind. An experiment put in an overlay on purpose wasn't applied (`Resource chaos-mesh.org/PodChaos e2-pod-kill is excluded in the settings`).

**The six scenarios** went up from the same definition; in B and D, through the whole admission. In D, B and A0, the e2e Job passed its 78 checks. And the run check earned its place before the runs: it is what found the application of Kyverno being put back again and again (fault 45).

**The merge, rehearsed.** The files of this branch say `main`, where they weren't yet. So everything was tried with the revision changed in the cluster, and the merge itself with a lab branch in the place of `main`: before the merge, the application `tools` says `app path does not exist` and touches nothing; 208 s after it, with nobody doing anything, the five applications were Synced and Healthy, on the same pods. From an empty cluster, the two files of [`argocd/README.md`](../../argocd/README.md#the-tools) had the tools up in 108 s.

## What it means for the experiment

- **Each run starts from the same point and says which:** the scenario from scratch, at a commit that goes with its results, checked before and after.
- **The scenarios differ only in their overlays:** one definition, one revision, the same tools.
- **Nothing puts back what a fault breaks but Kubernetes and the mesh,** which is what is measured.
- **The protocol gets simpler:** only the scenario that is measured exists.

## Pending

- **AKS** (Task 7, written and tried on kind, [terraform.md](terraform.md)): Terraform installs Argo CD and applies the three files of `argocd/`, which `kind/up.sh` applies here; what changes there (what some tools reserve, three replicas of Kyverno, the memory of Prometheus, the images) goes in with one parameter, `aks`, of the two applications that hold the rest.
- **The images of the registry** (Task 10): one component, which the base of the scenarios takes ([`images-ghcr`](../../kustomize/components/images-ghcr/kustomization.yaml)), that of the registry of GitHub, in kind since the second block of Task 10 and in AKS too ([ADR 0027](../adr/0027-aks-reads-the-registry-of-github.md)).
- **`main` protected** on GitHub, once CI is there (Task 6).
