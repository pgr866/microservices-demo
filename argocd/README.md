# What Argo CD deploys

[Argo CD](https://argo-cd.readthedocs.io) runs inside the cluster, compares it with what this repository says, and makes it the same. This folder tells it what to deploy.

| File | What it is |
|---|---|
| [`tools.yaml`](tools.yaml), [`tools/`](tools) | What is always in the cluster: Prometheus and Grafana, Chaos Mesh, k6 and, in kind, metrics-server |
| [`scenarios.yaml`](scenarios.yaml), [`scenarios/`](scenarios) | What is only there during a session: Istio, Kyverno, cert-manager, the public entrance and the list of scenarios |
| [`projects.yaml`](projects.yaml) | What Argo CD may read, and where it may write |
| [`session.sh`](session.sh) | Opens and closes a session |
| [`scenario.py`](scenario.py) | Deploys a scenario, takes it down, and checks it |

Three words of Argo CD:

- **Application:** a folder of git, or a chart, that goes to a namespace. `tools` and `scenarios` are applications that hold others.
- **ApplicationSet:** a template that writes one application for each scenario of a list.
- **Wave:** the order. What is in wave 1 waits until wave 0 is ready.

## At rest

[`kind/up.sh`](../kind/up.sh) installs Argo CD and the tools, with the settings of [`values/`](../values). They follow `main` by themselves: a commit arrives within 3 min, and what is changed by hand is put back.

```sh
kubectl get applications -n argocd     # ready when each one is Synced and Healthy
```

## A session

```sh
argocd/session.sh start                         # ~4 min
python3 argocd/scenario.py up boutique-a        # from scratch: 20 to 45 s
k6/run.sh boutique-a a-1                        # a run (k6/README.md)
python3 argocd/scenario.py down boutique-a
argocd/session.sh stop                          # also the scenarios that are up
```

The scenarios don't follow git by themselves, so that no commit changes the shop in the middle of a measurement ([ADR 0008](../docs/adr/0008-scenarios-deployed-on-request.md)). Until `up`, theirs are `OutOfSync` and `Missing`, and that is right.

`Synced` and `Healthy` don't say that the shop works (faults 43 and 48 of the [catalog](../docs/fault-catalog.md)). `scenario.py check` also looks that nobody has changed anything by hand, that every replica is there with its proxy, and that no pod of a test is left.

**Production.** A session may have one scenario that does follow git by itself, and that the [public entrance](../entrance/README.md) shows. There is none by default, and the campaign refuses to measure with one ([ADR 0029](../docs/adr/0029-the-cd-with-the-cluster.md)).

```sh
argocd/session.sh start main c                  # a session with C as production
argocd/session.sh production c                  # the same, with the session open; none takes it away
```

**The staging** of the CD, `boutique-staging`, is one more in the list. Its job deploys it and deletes it ([ADR 0030](../docs/adr/0030-the-staging-and-the-way-into-the-cluster.md)).

## The web page

Only to look, without a password, at `http://localhost:8080`:

```sh
kubectl port-forward -n argocd svc/argocd-server 8080:80
```

## Another revision

Argo CD only sees what is on GitHub. To try a branch, or to freeze the campaign in a tag, the revision changes in the cluster, and the files always say `main`:

```sh
argocd/session.sh start feat/x
kubectl patch application tools -n argocd --type merge -p '{"spec":{"source":{"targetRevision":"feat/x"}}}'
```

Before deleting the branch, both go back to `main` the same way.

## How far it reaches

Each application belongs to a project, and is refused if it asks for something outside of it: a scenario can only write in `boutique-*`, and a tool, in its namespace. That stops a mistake, not a person: Argo CD itself may do anything in the cluster, so who may push to `main` rules in it.

## In AKS

Terraform installs Argo CD and applies the same files ([`terraform/modules/argocd`](../terraform/modules/argocd/main.tf)), and tells them that it is AKS. With that, [`values/aks/`](../values/aks) counts too, and the public entrance has an address of the internet.
