# Local cluster (kind)

The cluster on this computer, made with [kind](https://kind.sigs.k8s.io): five nodes, each one a Docker container, set up like the cluster of AKS.

## Use

```sh
./kind/up.sh                           # creates it, or updates it if it is there
kubectl get applications -n argocd     # the tools: ready when each one is Synced and Healthy
kind delete cluster --name boutique
```

What `up.sh` does, in order:

1. Creates the five nodes ([`cluster.yaml`](cluster.yaml)).
2. Installs Cilium, the network ([`values/kind/cilium-values.yaml`](../values/kind/cilium-values.yaml)). Until it works, the nodes are `NotReady`.
3. Installs Argo CD ([`values/argocd-values.yaml`](../values/argocd-values.yaml)).
4. Tells Argo CD to install the tools that are always there: Prometheus and Grafana, Chaos Mesh, the scripts of k6 and metrics-server.

Istio, Kyverno and cert-manager are only needed with a scenario: [a session](../argocd/README.md#a-session) brings them, and takes them away.

The settings of each tool are in [`values/`](../values), the same here and in AKS. What changes in AKS is in [`values/aks/`](../values/aks), and what only this cluster has, in [`values/kind/`](../values/kind): Cilium and metrics-server, which AKS brings itself. Argo CD reads them from GitHub, not from this computer: a change arrives once it is in `main`.

## What it needs

Docker, [kind](https://kind.sigs.k8s.io/docs/user/quick-start/#installing-from-release-binaries) 0.33.0, [kubectl](https://kubernetes.io/docs/tasks/tools/install-kubectl-linux/) 1.36, [Helm](https://helm.sh/docs/intro/install/) 4.3.2 and the [Cilium CLI](https://docs.cilium.io/en/stable/gettingstarted/k8s-install-default/#install-the-cilium-cli) 0.20.3.

And, only once, to let Linux watch more files at a time. Without it some pods fail with `too many open files`:

```sh
printf 'fs.inotify.max_user_watches = 524288\nfs.inotify.max_user_instances = 512\n' | sudo tee /etc/sysctl.d/99-kind.conf
sudo sysctl --system
```

## Node pools

| Node | Pool | What runs there |
|---|---|---|
| `boutique-control-plane` | | Kubernetes itself |
| `boutique-worker` | `sistema` | The tools: Argo CD, Prometheus, Grafana, Istio, Kyverno, Chaos Mesh |
| `boutique-worker2` | `carga` | k6, and the tests of the shop |
| `boutique-worker3`, `boutique-worker4` | `app` | The shop |

`carga` and `app` have a taint: only the pods that ask for them get in. In AKS, `sistema` and `carga` are one machine.

## Versions

They follow AKS, not the latest release ([ADR 0001](../docs/adr/0001-kubernetes-and-cilium-versions.md)): Kubernetes is the one of AKS, and each tool, one that works with it. That of each chart is in [`argocd/tools`](../argocd/tools/templates) and [`argocd/scenarios`](../argocd/scenarios/templates).

| | Version | Kubernetes it is made for |
|---|---|---|
| Kubernetes | 1.36.4 | |
| Cilium | 1.19.11 | The one that AKS runs on 1.36 |
| Argo CD | 3.6.4 | 1.34 to 1.37 |
| Istio | 1.32.0 | 1.33 to 1.37 |
| Gateway API | 1.6.1 | The one of Istio 1.32 |
| Kyverno | 1.20.0 | 1.34 to 1.37 |
| cert-manager | 1.21.3 | 1.33 to 1.36 |
| Prometheus and Grafana | 3.16.0 and 13.3.2 | Its kube-state-metrics, 1.36 |
| Chaos Mesh | 2.8.9 | 1.35 to 1.37 |
| metrics-server | 0.8.0 | The one that AKS brings |

## Before measuring

Close everything else on the computer, and look at the memory that is left (`free -m`, the column `available`). The API server takes more with each session, and doesn't give it back. Under 3.5 GiB, this starts it again in a few seconds:

```sh
docker exec boutique-control-plane sh -c 'crictl stop $(crictl ps --name kube-apiserver -q)'
```
