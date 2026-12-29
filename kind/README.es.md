# Clúster local (kind)

*[English](README.md)*

El clúster de este ordenador, hecho con [kind](https://kind.sigs.k8s.io): cinco nodos, cada uno un contenedor de Docker, montado como el clúster de AKS.

## Uso

```sh
./kind/up.sh                           # lo crea, o lo actualiza si ya está
kubectl get applications -n argocd     # listo cuando cada herramienta está Synced y Healthy
kind delete cluster --name boutique
```

Lo que hace `up.sh`, por orden:

1. Crea los cinco nodos ([`cluster.yaml`](cluster.yaml)).
2. Instala Cilium, la red ([`values/kind/cilium-values.yaml`](../values/kind/cilium-values.yaml)). Hasta que funciona, los nodos están `NotReady`.
3. Instala Argo CD ([`values/argocd-values.yaml`](../values/argocd-values.yaml)).
4. Le dice a Argo CD que instale las herramientas: Prometheus y Grafana, Chaos Mesh, k6, Istio, Kyverno, cert-manager y metrics-server.
5. Le da la lista de escenarios. No se despliega ninguno hasta que [se pide](../argocd/README.es.md#un-escenario).

Los ajustes de cada herramienta están en [`values/`](../values/README.es.md), los mismos aquí y en AKS. Lo que cambia en AKS está en [`values/aks/`](../values/aks/README.es.md), y lo que solo tiene este clúster, en [`values/kind/`](../values/kind/README.es.md): Cilium y metrics-server, que AKS trae de serie. Argo CD los lee de GitHub, no de este ordenador: un cambio llega cuando está en `main`.

## Lo que necesita

Docker, [kind](https://kind.sigs.k8s.io/docs/user/quick-start/#installing-from-release-binaries) 0.33.0, [kubectl](https://kubernetes.io/docs/tasks/tools/install-kubectl-linux/) 1.36, [Helm](https://helm.sh/docs/intro/install/) 4.3.2 y la [línea de órdenes de Cilium](https://docs.cilium.io/en/stable/gettingstarted/k8s-install-default/#install-the-cilium-cli) 0.20.3.

Y, una sola vez, dejar que Linux vigile más archivos a la vez. Sin esto, algunos pods fallan con `too many open files`:

```sh
printf 'fs.inotify.max_user_watches = 524288\nfs.inotify.max_user_instances = 512\n' | sudo tee /etc/sysctl.d/99-kind.conf
sudo sysctl --system
```

## Pools de nodos

| Nodo | Pool | Qué corre ahí |
|---|---|---|
| `boutique-control-plane` | | El propio Kubernetes |
| `boutique-worker` | `sistema` | Las herramientas: Argo CD, Prometheus, Grafana, Istio, Kyverno, Chaos Mesh |
| `boutique-worker2` | `carga` | k6, y las pruebas de la tienda |
| `boutique-worker3`, `boutique-worker4` | `app` | La tienda |

`carga` y `app` tienen un taint: solo entran los pods que lo piden. En AKS, `sistema` y `carga` son una sola máquina.

## Versiones

Siguen a AKS, no a la última publicada ([ADR 0001](../docs/adr/0001-kubernetes-and-cilium-versions.md)): Kubernetes es el de AKS, y cada herramienta, una versión que funciona con él. La de cada chart está en [`argocd/tools`](../argocd/tools/templates/README.es.md) y [`argocd/scenarios`](../argocd/scenarios/templates/README.es.md).

| | Versión | Kubernetes para el que está hecha |
|---|---|---|
| Kubernetes | 1.36.4 | |
| Cilium | 1.19.11 | La que AKS usa en 1.36 |
| Argo CD | 3.6.4 | De 1.34 a 1.37 |
| Istio | 1.32.0 | De 1.33 a 1.37 |
| Gateway API | 1.6.1 | La de Istio 1.32 |
| Kyverno | 1.20.0 | De 1.34 a 1.37 |
| cert-manager | 1.21.3 | De 1.33 a 1.36 |
| Prometheus y Grafana | 3.16.0 y 13.3.2 | Su kube-state-metrics, 1.36 |
| Chaos Mesh | 2.8.9 | De 1.35 a 1.37 |
| metrics-server | 0.8.0 | La que trae AKS |

## Antes de medir

Cierra todo lo demás en el ordenador, y mira la memoria que queda (`free -m`, la columna `available`). El API server ocupa más con cada escenario que se despliega, y no lo devuelve. Por debajo de 3,5 GiB, esto lo vuelve a arrancar en unos segundos:

```sh
docker exec boutique-control-plane sh -c 'crictl stop $(crictl ps --name kube-apiserver -q)'
```
