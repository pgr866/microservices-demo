# Local cluster (kind)

*[Español](README.es.md)*

The cluster on this computer, made with [kind](https://kind.sigs.k8s.io) (*Kubernetes in Docker*): local, free and with five nodes, each one a Docker container. It has the same version of Kubernetes, the same IP ranges and the same network as AKS, so that the way of measuring carries over to the cloud.

## Bring it up

The first time, before it, [what the computer needs](#what-it-needs). From the root of the repository:

```sh
./kind/up.sh                           # creates it, or updates it if it is there
kubectl get applications -n argocd     # ready when each tool is Synced and Healthy, in a few minutes
```

The `boutique-*` ones are `OutOfSync` and `Missing`, and that is right: they are the scenarios, and none is deployed until [it is asked for](../argocd/README.md#a-scenario).

What `up.sh` does, in order:

1. Creates the five nodes ([`cluster.yaml`](cluster.yaml)).
2. Installs Cilium, the network ([`values/kind/cilium-values.yaml`](../values/kind/cilium-values.yaml)). Until it works, the nodes are `NotReady`.
3. Installs Argo CD ([`values/argocd-values.yaml`](../values/argocd-values.yaml)).
4. Tells Argo CD to install the tools: Prometheus and Grafana, Chaos Mesh, k6, Istio, Kyverno, cert-manager and metrics-server.
5. Gives it the list of scenarios.

It is **idempotent**: it can be repeated without breaking anything, and only applies what has changed. Argo CD reads from GitHub, not from this computer: a change arrives once it is in `main`.

```sh
kind get clusters                                 # whether it exists
docker ps --filter name=boutique                  # the five nodes, as containers
kind delete cluster --name boutique               # deletes it whole, with whatever is inside
```

After restarting the computer, the nodes come back by themselves as soon as Docker starts, with everything they had. If Docker is stopped, any of its commands wakes it up, such as `docker ps`.

## What each piece is

- **Cluster:** a set of machines divided into the **control plane** (the pieces that decide) and the **worker nodes** (where the apps run).
- **API server:** the only door of the cluster, which validates and keeps the **desired state**. `kubectl` only talks to it.
- **Controllers:** processes that work in a loop to bring reality to the desired state.
- **Scheduler:** chooses the node of each new pod.
- **kubelet:** the agent on each node that starts the containers and runs the health probes.
- **Helm:** a package manager (**charts**, with YAML templates and files of values), used to install the tools. The values are in [`values/`](../values/README.md).

## Node pools

A pool is a group of nodes with a role. It avoids interference when measuring.

| Node | Pool | What runs there |
|---|---|---|
| `boutique-control-plane` | | Kubernetes itself |
| `boutique-worker` | `sistema` | The tools: Argo CD, Prometheus, Grafana, Istio, Kyverno, Chaos Mesh |
| `boutique-worker2` | `carga` | k6, and the tests of the shop |
| `boutique-worker3`, `boutique-worker4` | `app` | The shop |

In AKS, `sistema` and `carga` are a single machine, [because the account allows no more](../terraform/README.md#what-azure-doesnt-allow-and-what-it-decided). There the shop has machines of its own, with their own CPU. In kind all the nodes share the CPU of the computer, so the pool only decides where each pod goes: **kind checks that the mechanisms work, not how much they give**.

### How the node of a pod is chosen

The **scheduler** doesn't move pods that are already placed. With each new pod, it first **filters** (discards the nodes where it doesn't fit) and then **scores** the ones that are left. Here it is directed with three things:

- **`nodeSelector`:** a simple rule, always mandatory. The pod only goes to nodes with an exact label (`pool: app`).
- **Taint:** a mark on a node to repel the pods that have no permission to get in. With `NoSchedule` it stops new pods from being placed, but leaves those that were already there. It is set when the node joins, so that no pod slips in before.
- **Toleration:** the pod's permission to get into a node with that taint. **It doesn't make it go there**: that is why, to keep the shop in `app`, it always comes with a `nodeSelector`. Without it, 2 of the 11 pods ended up on the node of the tools (fault 32).

The tools ask for no pool: they land on `sistema` because the other two repel them.

**It fails in silence:** if no node passes the filter (a label misspelled, a toleration missing), the new pod stays `Pending` and the old one goes on serving. The change is never applied, and nobody says so.

## Look at it

With a scenario up (`python3 argocd/scenario.py up boutique-d`), here D:

```sh
kubectl get nodes -L pool                                   # the nodes and their pool
kubectl get pods -A -o wide                                 # every pod, and which node each one is on
kubectl get pods -n boutique-d --watch                      # those of the shop, as they change (Ctrl+C to leave)
kubectl describe node boutique-worker3                      # its taint, its pods and how much it has reserved
kubectl top nodes                                           # the CPU and the memory that they really use
kubectl top pods -n boutique-d --containers                 # the same, by container: server is the app, istio-proxy its proxy
```

When something isn't right:

```sh
kubectl describe pod -n boutique-d -l app=frontend          # at the end, Events: why it doesn't start or doesn't fit
kubectl logs -n boutique-d deploy/frontend -c server        # what the app says; with --previous, what it said before it died
kubectl get events -n boutique-d --sort-by=.lastTimestamp   # what has happened, in order
kubectl explain deployment.spec.replicas                    # what a field of a YAML is
```

| What you see | What it means |
|---|---|
| `Pending` | No node takes it: it doesn't fit, or it lacks the toleration |
| `ImagePullBackOff` | It can't download its image |
| `CrashLoopBackOff` | It starts and dies in a loop: Kubernetes waits longer and longer between attempts, from 10 s to 5 min |
| `Running` and `1/2` in `READY` | It is alive, but one of its two containers isn't ready: it gets no traffic |
| Exit code 1, 143 or 137 | An error of the app; it was asked to stop (SIGTERM); it was killed (SIGKILL), for taking too long to stop or for going over its memory (`OOMKilled`) |

The web pages (the shop, Grafana, Prometheus and Argo CD) are in the [main README](../README.md#the-web-pages).

## What it needs

Docker, [kind](https://kind.sigs.k8s.io/docs/user/quick-start/#installing-from-release-binaries) 0.33.0, [kubectl](https://kubernetes.io/docs/tasks/tools/install-kubectl-linux/) 1.36, [Helm](https://helm.sh/docs/intro/install/) 4.3.2 and the [Cilium CLI](https://docs.cilium.io/en/stable/gettingstarted/k8s-install-default/#install-the-cilium-cli) 0.20.3.

And, only once, let Linux watch more files at a time. Without it, some pods fail with `too many open files`:

```sh
printf 'fs.inotify.max_user_watches = 524288\nfs.inotify.max_user_instances = 512\n' | sudo tee /etc/sysctl.d/99-kind.conf
sudo sysctl --system
```

## Versions

**Pinned, never `latest`:** the exact version of Kubernetes, of the charts and of the images is written down. That way kind and AKS run the same, and nothing changes in silence between two sessions of measuring.

They follow AKS, not the latest release ([ADR 0001](../docs/adr/0001-kubernetes-and-cilium-versions.md)): Kubernetes is the one of AKS, and each tool, a version that works with it. That of each chart is in [`argocd/tools`](../argocd/tools/templates).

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

Close everything else on the computer, and look at the memory that is left (`free -m`, the column `available`). The API server takes more with each scenario that is deployed, and doesn't give it back. Under 3.5 GiB, this starts it again in a few seconds:

```sh
docker exec boutique-control-plane sh -c 'crictl stop $(crictl ps --name kube-apiserver -q)'
```
