# What Argo CD deploys

[Argo CD](https://argo-cd.readthedocs.io) is a program inside the cluster that compares what this repository says with what is there, and makes it the same (Task 13). This directory says what it deploys, from where and how far it reaches. What it is, the measurements and what they mean are in the [note](../docs/notas/argocd.md); how it goes wrong without a word, in the [fault catalog](../docs/fault-catalog.md) (43 to 48); why the tools follow git by themselves and the scenarios don't, in [ADR 0008](../docs/adr/0008-scenarios-deployed-on-request.md); the install, in [`kind/README.md`](../kind/README.md#argo-cd).

| File | What it holds |
|---|---|
| [`projects.yaml`](projects.yaml) | Which repositories Argo CD may read and where it may write: five projects, each with its limits |
| [`tools.yaml`](tools.yaml) | The application `tools`, which holds those that stay in the cluster, also at rest |
| [`tools/`](tools) | Prometheus and Grafana (wave 0), what the experiment reads of them (`observability/`, wave 1), Chaos Mesh, the namespace of k6 and, only in kind, metrics-server (wave 0) |
| [`scenarios.yaml`](scenarios.yaml) | The application `scenarios`, which holds those of a session |
| [`scenarios/`](scenarios) | The CRDs of Istio (wave 0); istiod, its node agent and Kyverno (1); Kyverno's policies (2); and the ApplicationSet with one application per scenario and one for the staging of the CD (3) |
| [`session.sh`](session.sh) | Starts a session, changes the scenario that plays production, and stops it without leaving anything |
| [`scenario.py`](scenario.py) | Deploys a scenario from scratch, takes it down, and checks that it is what git says; `k6/run.sh` calls it |
| [`lab/application-a.yaml`](lab/application-a.yaml) | Scenario A following git by itself, to see what that does and what it misses |
| [`lab/application-autoscaled.yaml`](lab/application-autoscaled.yaml) | Scenario D following git by itself with the autoscaler of the demo, and Argo CD leaving its pods to it (fault 72) |

## The pieces

**An application** is an object of the API that says: this path of this repository, at this revision, in this namespace. Argo CD renders it (Kustomize or Helm) and gives two answers: whether the cluster has what git says (`Synced`, `OutOfSync`) and whether what there is works (`Healthy`, `Progressing`, `Degraded`, `Missing`). One doesn't imply the other, and neither says that the shop works.

**An app-of-apps** is an application whose objects are other applications: applying one brings the rest. `tools` and `scenarios` are two, each a directory of applications with two blanks, the revision and whether the cluster is that of AKS, which they take from the one that holds them: it is a Helm chart only for that.

**An ApplicationSet** writes applications from one template and a list: the six scenarios differ in their overlay, and here in one word. The staging of the CD is one more element of the list. And the one that plays production, when a session asks for one, gets the automated sync from a patch of the template (`templatePatch`) that only applies to it.

**A wave** is the order within an application: the objects of wave 1 wait until those of wave 0 are healthy. For an application inside another one, healthy means synced too ([`kind/argocd-values.yaml`](../kind/argocd-values.yaml)).

## At rest

The application `tools`, at `main`: Prometheus and Grafana, `observability/`, Chaos Mesh, the namespace of k6 and, only in kind, metrics-server ([`autoscaling/`](../autoscaling/README.md)), with the values of [`kind/`](../kind/README.md). What changes in `main` arrives within 3 min, what is changed by hand is put back, and what leaves git is deleted.

```sh
kubectl apply -f argocd/projects.yaml -f argocd/tools.yaml
kubectl get applications -n argocd                             # each one Synced and Healthy
```

The shop by hand (`boutique`) isn't in git for Argo CD: no project may write there.

## A session

```sh
argocd/session.sh start                                        # Istio, Kyverno, its policies, the entrance and the seven applications: ~4 min
argocd/session.sh start main c                                 # the same, with C as production
argocd/session.sh production c                                 # with the session open, C plays production; none, nobody
python3 argocd/scenario.py up boutique-a                       # from scratch, at the latest commit of its revision: 20 to 45 s
FAULT=chaos/e2-pod-kill.yaml k6/run.sh boutique-a a-1          # checks it before and after (k6/README.md)
python3 argocd/scenario.py up boutique-a                       # again, for the next run: down, an empty Redis, and up
python3 argocd/scenario.py down boutique-a
argocd/session.sh stop                                         # also the scenarios that are up: 1 to 2 min
```

The six applications of the scenarios and that of the staging are always there, and only what is asked for is deployed: the others show `OutOfSync` and `Missing`, which is how they should be. In kind two fit under load.

**The scenario that plays production** follows the revision of the session by itself, each new commit within 3 min, and is put back if somebody changes it: the only scenario with the automated sync. **None by default** ([ADR 0029](../docs/adr/0029-the-cd-with-the-cluster.md)): the campaign, `scenario.py` and the questions of a session refuse to work with one, since it would deploy a commit next to what is measured. `production` changes only that value, in place, also in AKS, where the application has another one that `start` doesn't know (`CONTEXT=boutique-aks argocd/session.sh production c`): Argo CD deploys the new one from scratch, and the one before is taken down. Moving an open session to another branch at the same commit, Argo CD kept what it had rendered by commit, and the scenarios went on reading the branch before (fault 65): `start` asks it to render again, and waits until they read the new one.

**The staging of the CD** ([ADR 0030](../docs/adr/0030-the-staging-and-the-way-into-the-cluster.md)) is scenario B, with the images of the pull request of the digests and the test of the shop, in `boutique-staging`. Its job asks for it ([`azure/staging.py`](../azure/staging.py)), next to the production, and takes it down after.

**The public entrance** ([`entrance/`](../entrance/README.md)) goes with the session, after istiod and cert-manager, to the `frontend` of the scenario that plays production, if there is one ([ADR 0026](../docs/adr/0026-the-public-entrance.md)). It is healthy once its Gateway accepts its route, also while that scenario isn't up: the check of the health of a route is ours ([`kind/argocd-values.yaml`](../kind/argocd-values.yaml)), since the one that Argo CD brings gave it as ill until then, and the session never ended.

**`up`** waits for the tools to be synced and healthy, deletes the scenario if it was there, asks git for the latest commit, syncs it and waits until `check` finds nothing.

**`check`** says whether the scenario is what git says, which `Synced` and `Healthy` alone don't (faults 43 and 48). Besides them, it looks at five things: no Deployment changed since it was created (its `generation` is 1), every replica available and at least one, the proxy in every pod if the namespace is in the mesh, no pod running that isn't of the shop (a load by hand, a noisy neighbor that was left there), and, with `--since`, that Argo CD synced nothing since that moment. Its output, with the commit that was measured, is `scenario.json` in the results of each run.

**By hand,** without Argo CD, a scenario still goes up with `kubectl apply -k` ([`kustomize/README.md`](../kustomize/README.md#a-new-scenario)), as long as the session isn't started: with its application there, `k6/run.sh` wants it deployed by Argo CD.

## The web page

```sh
kubectl port-forward -n argocd svc/argocd-server 8080:80 &     # http://localhost:8080, with no password, only to look
```

Each application with its objects, their state, what differs from git and the commits it went through. It can't change anything: its role is read-only, and its ServiceAccount has no right to write in the API server. What changes the cluster is a commit or `kubectl`.

## Another revision

Argo CD only sees what is on GitHub. To try a branch before merging it, or to freeze the campaign in a tag, the revision changes in the cluster, never in the files, which always say `main`. Every application takes it from the one that holds it:

```sh
argocd/session.sh start feat/x                                 # a session at a branch, a tag or a commit
kubectl patch application tools -n argocd --type merge -p '{"spec":{"source":{"targetRevision":"feat/x"}}}'
kubectl patch application tools -n argocd --type merge -p '{"spec":{"source":{"targetRevision":"main"}}}'      # before the branch is deleted
```

A branch that is gone doesn't break what is deployed: the applications show `Unknown`, with the reason, and nothing is touched until the revision exists again.

To see a commit at once instead of within 3 min: `kubectl annotate application <name> -n argocd argocd.argoproj.io/refresh=normal --overwrite`.

## How far it reaches

Each application belongs to a project, and is refused if it asks for anything outside its limits:

| Project | Reads | Writes |
|---|---|---|
| `apps` (`tools` and `scenarios`) | This repository | Applications and ApplicationSets, in `argocd` |
| `tools` | This repository, the charts of Prometheus, Chaos Mesh, Istio, Kyverno and cert-manager, and the definitions of Gateway API | Their namespaces and that of the entrance, and for the whole cluster CRDs, roles, webhooks and Kyverno's policies |
| `metrics` | This repository and the chart of metrics-server | Only `kube-system`, and only the kinds of its chart: its Deployment, Service, ServiceAccount and the binding to a role there, and for the whole cluster its roles and its API. In AKS, nothing: AKS brings its own |
| `scenarios` | This repository | The namespaces `boutique-*` |
| `default` | Nothing | Nothing: for an application that forgets its project |

What that is worth: an overlay with a role of cluster admin was refused whole, and nothing of it was applied. But it is Argo CD that keeps to it, not Kubernetes: its ServiceAccount may do anything in the cluster, and who may push to `main` chooses what it deploys, also another application in the project `tools`. The projects stop a mistake; what stops a person is who may push to the repository, and who may write in the namespace `argocd`. That is also why [`projects.yaml`](projects.yaml) is applied by hand (by Terraform in AKS) and isn't among what Argo CD syncs: a commit could widen its own limits.

## What is never here

- **The experiments of [`chaos/`](../chaos/README.md).** Argo CD would create each one again whenever it was missing. `k6/run.sh` creates and deletes the one of its run.
- **The Jobs of k6.** One per run, created by the same script.
- **Argo CD itself,** which Helm installs (Terraform in AKS).

It leaves alone what it didn't create: the Jobs in `k6`, the test pods in a scenario, the objects that Chaos Mesh keeps for each pod it touched. It knows its own by an annotation (`argocd.argoproj.io/tracking-id`).

## In AKS

Terraform installs Argo CD and gives it the same three files, with one parameter more in `tools` and in `scenarios`, `aks` ([`terraform/modules/argocd`](../terraform/modules/argocd/main.tf)). They pass it on, and with it:

- **The values of [`aks/`](../aks) go over those of [`kind/`](../kind)** in four tools: what istiod, its agent and Kyverno reserve, so that everything that isn't the shop fits in one machine of 2 CPUs ([ADR 0017](../docs/adr/0017-three-machines-in-aks.md)); three replicas of Kyverno; and more memory for Prometheus.
- **The public entrance has an address of the internet,** a name of Azure and a certificate of Let's Encrypt, only while there is a production ([`entrance/`](../entrance/README.md)).

The images are the same as in kind, from the registry of GitHub ([ADR 0027](../docs/adr/0027-aks-reads-the-registry-of-github.md)). Without the parameter, what comes out is what kind has, byte by byte.

```sh
helm template scenarios argocd/scenarios --set aks=true        # what changes
```

### The images of the registry

The six scenarios and the staging run the images that the CD signed, by their digest, from a registry, never those built on this computer: in B and D the others are refused. The registry is the one of GitHub, in kind and in AKS ([ADR 0027](../docs/adr/0027-aks-reads-the-registry-of-github.md)), and the component is [`kustomize/components/images-ghcr`](../kustomize/components/images-ghcr), written by [`ci/component.py`](../ci/component.py) after checking each signature, in the pull request that the CD opens ([ADR 0028](../docs/adr/0028-the-pull-request-of-the-digests.md)). In the template of the ApplicationSet:

```yaml
      source:
        path: "kustomize/overlays/{{ .overlay }}"
        kustomize:
          components: [../../components/images-ghcr]
```

Argo CD adds it to the list of components of each overlay before rendering it: the ten images of the shop change, with their pull policy, and Redis goes to the copy that the CD keeps, with the same digest. Against one more overlay per scenario on top of each, there is one place that says it, and the CD pipeline changes one file, the component. What `kubectl kustomize` renders from an overlay alone isn't a scenario that runs: the CI renders each one with its component, as Argo CD does, since an entry that matches no image says nothing (fault 25), and checks the signature of each image of B and D.

## Lab

```sh
sed 's|targetRevision: main|targetRevision: lab/x|' argocd/lab/application-a.yaml | kubectl apply -f -
kubectl get application lab-a -n argocd -w
kubectl delete application lab-a -n argocd                     # with its namespace, and whatever was in it
```

Scenario A with automated sync, `selfHeal` and `prune`, at a branch of its own for the commits that go wrong. It needs Istio, and no session: the ApplicationSet has an application for the same namespace. The branch is deleted afterwards (`git push origin --delete lab/x`).

[`lab/application-autoscaled.yaml`](lab/application-autoscaled.yaml) is the same for D with the autoscaler of the demo in git, and Argo CD told neither to compare nor to write the pods of `frontend`: without that, the two fight over them (fault 72). With a session open and D not deployed by the ApplicationSet, since both would write in `boutique-d` ([`autoscaling/README.md`](../autoscaling/README.md#with-argo-cd)).
