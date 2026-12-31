# What Argo CD deploys

*[Español](README.es.md)*

**GitOps:** what the cluster must have is in git, and a program inside the cluster enforces it. Changing something is a commit, and going back, reverting it. That program is [Argo CD](https://argo-cd.readthedocs.io), and this folder tells it what to deploy.

| File | What it is |
|---|---|
| [`tools.yaml`](tools.yaml), [`tools/`](tools/README.md) | The tools: Prometheus and Grafana, Chaos Mesh, k6, Istio, Kyverno, cert-manager and, in kind, metrics-server |
| [`scenarios.yaml`](scenarios.yaml), [`scenarios/`](scenarios) | The list of scenarios, and production when there is one |
| [`projects.yaml`](projects.yaml) | What Argo CD may read, and where it may write |
| [`scenario.py`](scenario.py) | Deploys a scenario, takes it down and checks it |

## How it works

- **Pull:** Argo CD goes to GitHub for the changes, every ~3 min. The connection goes out of the cluster and nobody comes into it: that is why it works in kind.
- **Application:** the object that tells it what to deploy and where: which folder of the repository, at which revision (branch, tag or commit) and in which namespace. For example, `kustomize/overlays/b` of `main` in `boutique-b`.
- **`Synced`:** the cluster has what git says, only in the fields that git writes.
- **`Healthy`:** it works according to Kubernetes. **Neither of them says that the shop works:** with the catalog at 0 replicas it stayed `Synced` and `Healthy` while the user saw 503 errors (fault 43).
- **Automatic sync:** it applies each new commit by itself. With **`selfHeal`**, what is changed by hand goes back to what git says; with **`prune`**, what is deleted from git is deleted from the cluster.
- **App-of-apps:** an Application that holds others. `tools` is installed, and it creates those of Prometheus, Istio…
- **ApplicationSet:** a template and a list. It writes an Application for each scenario.
- **Wave:** the order. What is in wave 1 waits until wave 0 is ready.
- **AppProject:** the permissions of a group of Applications: which repositories they read from and which namespaces they write in.

## The tools

[`kind/up.sh`](../kind/up.sh) installs Argo CD, and Argo CD the tools, with the settings of [`values/`](../values/README.md). They follow `main` by themselves.

```sh
kubectl get applications -n argocd     # ready when each tool is Synced and Healthy
```

## A scenario

```sh
python3 argocd/scenario.py up boutique-a        # from scratch: 20 to 45 s
python3 argocd/scenario.py check boutique-a     # whether it is what git says, with nothing changed by hand
kubectl get pods -n boutique-a
kubectl port-forward -n boutique-a svc/frontend 8082:80      # the shop, at http://localhost:8082
k6/run.sh boutique-a a-1                        # a run (k6/README.md)
python3 argocd/scenario.py down boutique-a      # deletes it, with its namespace
```

Those there are: `boutique-a`, `-b`, `-c`, `-d`, `-a0` and `-c-prime` ([what each one has](../kustomize/README.md#the-scenarios)).

- **They don't follow git by themselves** ([ADR 0008](../docs/adr/0008-scenarios-deployed-on-request.md)): a commit in the middle of a test would change the shop, and `selfHeal` would undo the fault that is provoked. Until `up`, they are `OutOfSync` and `Missing`, and that is right.
- **Only the one being measured exists.** The others would use CPU next to it.
- **`check` looks at what Argo CD doesn't say:** that nobody has changed anything by hand, that every replica is there with its proxy, and that no pod of a test is left. `k6/run.sh` calls it before and after each run.

**The staging** of the CD, `boutique-staging`, is one more in the list. Its job deploys it and deletes it ([`ci/`](../ci/README.md#the-staging)).

## Production

[Every measure of the project in use at once](../kustomize/overlays/production/kustomization.yaml), in `boutique-production`, with its [public entrance](../entrance/README.md). There is none by default, and the campaign refuses to measure with it ([ADR 0040](../docs/adr/0040-production-is-a-scenario-of-its-own.md)). To have it, and with `false` to take it away:

```sh
kubectl patch application scenarios -n argocd --type=merge -p '{"spec":{"source":{"helm":{"valuesObject":{"production":true}}}}}'
kubectl get application boutique-production entrance -n argocd     # up when both are Synced and Healthy, in less than a minute
kubectl port-forward -n boutique-production svc/frontend 8082:80   # the shop, at http://localhost:8082
```

**It follows `main` by itself,** as the tools do: merging the pull request of the CD is deploying. In kind, a change in git arrived under 80 pages a second without a single failure in 11,193 pages.

### The autoscaler

The **HPA** (*HorizontalPodAutoscaler*) is an object that names a Deployment, a minimum and a maximum of pods, and a target of CPU use, as a percentage of what each pod reserves. Every 15 s, a controller works out how many pods would leave the use at the target and writes that number in the Deployment. It is **horizontal** because it changes how many pods there are, not how big each one is.

**An example:** two pods of `frontend` reserve 100m and use 90m, 90 %. With a target of 80 %, it asks for 2 × 90 / 80 = 2.25, and rounds up to 3. It adds pods as soon as they are needed; to take them away it waits 5 min.

- **Only in production, and only on `frontend`** ([`autoscaler.yaml`](../kustomize/overlays/production/autoscaler.yaml)): from 2 to 4 pods, at 80 %. In AKS only 3 fit.
- **Out of the experiment, on purpose:** the number of pods would change by itself, and each run would measure a different scenario. And it is no help against the faults that are measured: it takes ~50 s to add a pod, and after a pod-kill the new one is ready in 3-5 s.
- **It looks at the CPU of the app, not of the pod:** the proxy uses as much or more, and would make it add pods that aren't needed (fault 71).
- **`metrics-server`** tells it how much CPU each pod uses. AKS brings it; in kind Argo CD installs it.
- **It would fight with Argo CD,** because both write the number of pods. That is why in production git doesn't say it, and the HPA decides it (fault 72).

**See it work,** in kind and with scenario D, because the load can't reach production (~5 min):

```sh
python3 argocd/scenario.py up boutique-d
kubectl create -n boutique-d -f kustomize/overlays/production/autoscaler.yaml
WARMUP=1m RATES=20,120 k6/run.sh boutique-d hpa calibration
```

And meanwhile, in another terminal, the use that it reads and the pods that it asks for:

```sh
kubectl get hpa frontend -n boutique-d --watch
```

At 20 pages a second it uses 18 % of what it reserves, and stays at 2 pods. At 120 it goes over 100 %, and asks for a third one, which brings it down to 74 %. At the end, `run.sh` says `NOT VALID`, and it is right: with more pods, D isn't what git says. To leave it as it was, `scenario.py down`. The whole demo, in the [note](../docs/notes/autoscaling.md).

## The web page

Only to look, without a password, at <http://localhost:8080>:

```sh
kubectl port-forward -n argocd svc/argocd-server 8080:80
```

- **The front page** has a card for each application, with its two states. They are filtered on the left.
- **Inside one,** the tree of everything it has deployed, with the health of each object: the Deployment, its ReplicaSet and its pods. Clicking on one shows its YAML, its events and its log. *Sync Status* says the commit, and *Diff*, what differs from git.
- **The buttons** *Sync* or *Delete* are there, but it refuses them: you come in as a reader.

## Another revision

Argo CD only sees what is on GitHub. To try a branch, or to freeze the campaign in a tag, the revision is changed in the cluster, and the files always say `main`:

```sh
kind/up.sh feat/x     # everything reads that branch
kind/up.sh            # back to main, before deleting the branch
```

## What makes it reliable

- **The ApplicationSet creates and updates, but never deletes** (`create-update`). Without that, taking a scenario off the list deleted its shop in 30 s (fault 46).
- **The waves wait for `Synced`, not only for `Healthy`.** istiod looked healthy before its installation was over, and a scenario was deployed without proxies (fault 48).
- **Each retry reads git again** (`refresh`). Without it, it went on retrying a bad commit that was already fixed: 322 s down instead of 34 (fault 44).
- **The projects aren't among what Argo CD deploys:** `kind/up.sh` applies them (in AKS, Terraform). If not, a commit could widen its own permissions.
- **It doesn't touch what the scripts create:** neither the experiments of Chaos Mesh, left out in its settings, nor the Jobs of k6.

**How far it reaches:** a scenario can only write in `boutique-*`, and a tool, in its namespace. That stops a mistake, not a person: Argo CD can do anything in the cluster, so whoever can push to `main` rules it. That is why `main` only accepts pull requests with a green CI.

## In AKS

Terraform installs Argo CD and applies the same files ([`terraform/argocd`](../terraform/argocd/main.tf)), and tells them that it is AKS. With that, [`values/aks/`](../values/aks) counts too, and the public entrance has an address on the internet. The same commands, with `--context boutique-aks` ([a session](../terraform/README.md#a-session)).

Why it is like this, in the [note](../docs/notes/argocd.md); the faults, with their number, in the [catalog](../docs/fault-catalog.md).
