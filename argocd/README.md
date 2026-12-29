# What Argo CD deploys

*[Español](README.es.md)*

[Argo CD](https://argo-cd.readthedocs.io) runs inside the cluster, compares it with what this repository says, and makes it the same. This folder tells it what to deploy.

| File | What it is |
|---|---|
| [`tools.yaml`](tools.yaml), [`tools/`](tools) | The tools: Prometheus and Grafana, Chaos Mesh, k6, Istio, Kyverno, cert-manager and, in kind, metrics-server |
| [`scenarios.yaml`](scenarios.yaml), [`scenarios/`](scenarios) | The list of scenarios, and production when there is one |
| [`projects.yaml`](projects.yaml) | What Argo CD may read, and where it may write |
| [`scenario.py`](scenario.py) | Deploys a scenario, takes it down, and checks it |

Three words of Argo CD:

- **Application:** a folder of git, or a chart, that goes to a namespace. `tools` and `scenarios` are applications that hold others.
- **ApplicationSet:** a template that writes one application for each scenario of a list.
- **Wave:** the order. What is in wave 1 waits until wave 0 is ready.

## The tools

[`kind/up.sh`](../kind/up.sh) installs Argo CD, and Argo CD the tools, with the settings of [`values/`](../values). They follow `main` by themselves: a commit arrives within 3 min, and what is changed by hand is put back.

```sh
kubectl get applications -n argocd     # ready when each tool is Synced and Healthy
```

## A scenario

```sh
python3 argocd/scenario.py up boutique-a        # from scratch: 20 to 45 s
k6/run.sh boutique-a a-1                        # a run (k6/README.md)
python3 argocd/scenario.py down boutique-a
```

The scenarios don't follow git by themselves, so that no commit changes the shop in the middle of a measurement ([ADR 0008](../docs/adr/0008-scenarios-deployed-on-request.md)). Until `up`, theirs are `OutOfSync` and `Missing`, and that is right.

`Synced` and `Healthy` don't say that the shop works (faults 43 and 48 of the [catalog](../docs/fault-catalog.md)). `scenario.py check` also looks that nobody has changed anything by hand, that every replica is there with its proxy, and that no pod of a test is left.

**The staging** of the CD, `boutique-staging`, is one more in the list. Its job deploys it and deletes it ([ADR 0030](../docs/adr/0030-the-staging-and-the-way-into-the-cluster.md)).

## Production

[Every measure of the project in use at once](../kustomize/overlays/production/kustomization.yaml), in `boutique-production`, with its [public entrance](../entrance/README.md). There is none by default, and the campaign refuses to measure with it ([ADR 0040](../docs/adr/0040-production-is-a-scenario-of-its-own.md)). To have it, and with `false` to take it away:

```sh
kubectl patch application scenarios -n argocd --type=merge -p '{"spec":{"source":{"helm":{"valuesObject":{"production":true}}}}}'
kubectl get application boutique-production entrance -n argocd     # up when both are Synced and Healthy, in less than a minute
```

It follows `main` by itself, as the tools.

## The web page

Only to look, without a password, at `http://localhost:8080`:

```sh
kubectl port-forward -n argocd svc/argocd-server 8080:80
```

## Another revision

Argo CD only sees what is on GitHub. To try a branch, or to freeze the campaign in a tag, the revision changes in the cluster, and the files always say `main`:

```sh
kind/up.sh feat/x     # everything reads that branch
kind/up.sh            # back to main, before deleting the branch
```

## How far it reaches

Each application belongs to a project, and is refused if it asks for something outside of it: a scenario can only write in `boutique-*`, and a tool, in its namespace. That stops a mistake, not a person: Argo CD itself may do anything in the cluster, so who may push to `main` rules in it.

## In AKS

Terraform installs Argo CD and applies the same files ([`terraform/argocd`](../terraform/argocd/main.tf)), and tells them that it is AKS. With that, [`values/aks/`](../values/aks) counts too, and the public entrance has an address of the internet.
