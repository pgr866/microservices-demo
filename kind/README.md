# Local cluster (kind)

A [kind](https://kind.sigs.k8s.io) cluster with 1 control plane and 4 workers, each one a Docker container, with [Cilium](https://cilium.io) as its network, set up like the AKS cluster: NetworkPolicies behave the same here and in Azure.

| File | What it holds |
|---|---|
| [`up.sh`](up.sh), [`cluster.yaml`](cluster.yaml), [`cilium-values.yaml`](cilium-values.yaml) | Create the cluster: its nodes and their pools, and Cilium |
| `*-values.yaml`, the other seven | The values of the Helm chart of each tool, with the reason of each one. AKS uses them too, all but those of metrics-server, with what changes there on top ([`aks/`](../aks)) |

## Versions

They follow AKS, not the latest release, and change by hand, together ([ADR 0001](../docs/adr/0001-kubernetes-and-cilium-versions.md)). Argo CD installs every tool but itself and Cilium: the version of each chart is in [`argocd/tools`](../argocd/tools/templates) and [`argocd/scenarios`](../argocd/scenarios/templates).

| | Version | Why |
|---|---|---|
| Kubernetes | 1.36.4 (`kindest/node`, by digest) | GA in AKS until June 2027, past the end of the experiment |
| Cilium | 1.19.11 | The minor that AKS runs on Kubernetes 1.36. Upstream tests it up to 1.35; Microsoft supports it on 1.36 |
| Argo CD | 3.6.4 (chart 10.20.4) | Tested on Kubernetes 1.34 to 1.37 |
| Istio | 1.32.0 | Supported on Kubernetes 1.33 to 1.37, until ~June 2027. The add-on of AKS isn't used |
| Gateway API | 1.6.1 | The one that Istio 1.32 is made for |
| Kyverno | 1.20.0 (chart 3.10.0) | Tested on Kubernetes 1.34 to 1.37 |
| cert-manager | 1.21.3 | Tested on Kubernetes 1.33 to 1.36 |
| kube-prometheus-stack | 94.3.0 (Prometheus 3.16.0, Grafana 13.3.2) | Its kube-state-metrics, 2.20.0, is the release built for Kubernetes 1.36 |
| Chaos Mesh | 2.8.9 | Supported on Kubernetes 1.35 to 1.37 |
| metrics-server | 0.8.0 (chart 3.13.0) | The one that AKS brings, which is why only kind installs it |

On this computer, in the `PATH`: Docker, [kind](https://kind.sigs.k8s.io/docs/user/quick-start/#installing-from-release-binaries) 0.33.0 (the image of the nodes is built for it), [kubectl](https://kubernetes.io/docs/tasks/tools/install-kubectl-linux/) 1.36.x, [Helm](https://helm.sh/docs/intro/install/) 4.3.2 and the [Cilium CLI](https://docs.cilium.io/en/stable/gettingstarted/k8s-install-default/#install-the-cilium-cli) 0.20.3. And, once, more files watched at a time than Linux allows by default, or pods fail with `too many open files`:

```sh
printf 'fs.inotify.max_user_watches = 524288\nfs.inotify.max_user_instances = 512\n' |
  sudo tee /etc/sysctl.d/99-kind.conf
sudo sysctl --system
```

## Use

```sh
./kind/up.sh                                                    # the cluster and Cilium; again, after changing cilium-values.yaml
helm repo add argo https://argoproj.github.io/argo-helm
helm install argocd argo/argo-cd --version 10.20.4 -n argocd --create-namespace -f kind/argocd-values.yaml --wait --timeout 15m
kubectl apply -f argocd/projects.yaml -f argocd/tools.yaml      # the tools, within ~3 min
kubectl get applications -n argocd                              # each one Synced and Healthy

kind delete cluster --name boutique
```

Until Cilium is up, the nodes stay `NotReady`: nothing gives the pods an IP. On a new cluster each node downloads its images on its own, several minutes on a slow connection.

After a reboot the nodes start again with Docker. If `kubectl` gets `connection refused`, Docker isn't running yet: any command of it starts it (`docker ps`).

**At rest,** the cluster holds Argo CD and what it keeps as git says: Prometheus and Grafana, the namespace `k6` with its scripts, Chaos Mesh with no experiment, and metrics-server. Istio, Kyverno, cert-manager and the scenarios come with [a session](../argocd/README.md#a-session), and go with it. Two scenarios at a time fit in the memory of this computer (13.6 GiB), not the four.

## Images

The nodes download the images of the shop from the registry of GitHub, which the CD of `main` builds and signs: none is built here. A change of a service is tried before that with [Compose](../compose.yaml), with [`e2e/run.sh`](../e2e/README.md) and by the CI in its pull request.

## Node pools

A pool is a label on its nodes, and a taint that keeps every other pod off them:

| Node | Pool | Taint | What runs there |
|---|---|---|---|
| `boutique-worker` | `sistema` | none | What asks for no pool: Argo CD, Prometheus, Grafana, istiod, Kyverno, the controller of Chaos Mesh |
| `boutique-worker2` | `carga` | `pool=carga:NoSchedule` | The Jobs of [`k6/`](../k6/README.md) and of [`e2e/`](../e2e/README.md) |
| `boutique-worker3`, `boutique-worker4` | `app` | `pool=app:NoSchedule` | The shop, in every scenario, and the agent of Chaos Mesh |

A toleration only lets a pod in: to send it there it takes a `nodeSelector` too (fault 32 of the [fault catalog](../docs/fault-catalog.md)). In kind the pools separate where each pod goes, not the CPU: the five nodes share that of this computer. In AKS, `sistema` and `carga` are one machine, without a taint ([ADR 0017](../docs/adr/0017-three-machines-in-aks.md)), and the same files work in both.

```sh
kubectl get nodes -L pool
kubectl get pods -A -o wide --field-selector spec.nodeName=boutique-worker3
```

## Before measuring

Nothing else running on the computer: a video in the browser took the slowest pages of C from 38 to 63 ms (fault 52). And memory left, 5 GiB for two scenarios at once: the API server grows with each session, and doesn't give it back ([the note](../docs/notas/argocd.md#what-it-costs)). Its kubelet starts it again in a few seconds:

```sh
free -m
docker exec boutique-control-plane sh -c 'crictl stop $(crictl ps --name kube-apiserver -q)'
```
