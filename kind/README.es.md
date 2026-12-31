# Clúster local (kind)

*[English](README.md)*

El clúster de este ordenador, hecho con [kind](https://kind.sigs.k8s.io) (*Kubernetes in Docker*): local, gratuito y con cinco nodos, cada uno un contenedor de Docker. Usa la misma versión de Kubernetes, los mismos rangos de IP y la misma red que AKS, para que la metodología de medición sea extrapolable a la nube.

## Levantarlo

La primera vez, antes, [lo que necesita el ordenador](#lo-que-necesita). Desde la raíz del repositorio:

```sh
./kind/up.sh                           # lo crea, o lo actualiza si ya está
kubectl get applications -n argocd     # listo cuando cada herramienta está Synced y Healthy, en unos minutos
```

Las `boutique-*` salen `OutOfSync` y `Missing`, y es lo correcto: son los escenarios, y no se despliega ninguno hasta que [se pide](../argocd/README.es.md#un-escenario).

Lo que hace `up.sh`, por orden:

1. Crea los cinco nodos ([`cluster.yaml`](cluster.yaml)).
2. Instala Cilium, la red ([`values/kind/cilium-values.yaml`](../values/kind/cilium-values.yaml)). Hasta que funciona, los nodos están `NotReady`.
3. Instala Argo CD ([`values/argocd-values.yaml`](../values/argocd-values.yaml)).
4. Le dice a Argo CD que instale las herramientas: Prometheus y Grafana, Chaos Mesh, k6, Istio, Kyverno, cert-manager y metrics-server.
5. Le da la lista de escenarios.

Es **idempotente**: se puede repetir sin romper nada, y solo aplica lo que ha cambiado. Argo CD lee de GitHub, no de este ordenador: un cambio llega cuando está en `main`.

```sh
kind get clusters                                 # si existe
docker ps --filter name=boutique                  # los cinco nodos, como contenedores
kind delete cluster --name boutique               # lo borra entero, con lo que tenga dentro
```

Tras reiniciar el ordenador, los nodos vuelven solos en cuanto arranca Docker, con todo lo que tenían. Si Docker está parado, lo despierta cualquier orden suya, como `docker ps`.

## Qué es cada pieza

- **Clúster:** conjunto de máquinas dividido en **plano de control** (las piezas que deciden) y **nodos workers** (donde corren las apps).
- **API server:** puerta única del clúster, que valida y guarda el **estado deseado**. `kubectl` solo habla con él.
- **Controladores:** procesos que trabajan en bucle para igualar la realidad al estado deseado.
- **Scheduler:** elige el nodo de cada pod nuevo.
- **kubelet:** agente en cada nodo que arranca los contenedores y ejecuta las probes de salud.
- **Helm:** gestor de paquetes (**charts**, con plantillas YAML y ficheros de valores), usado para instalar las herramientas. Los valores están en [`values/`](../values/README.es.md).

## Pools de nodos

Un pool es un grupo de nodos con un rol. Sirve para evitar interferencias al medir.

| Nodo | Pool | Qué corre ahí |
|---|---|---|
| `boutique-control-plane` | | El propio Kubernetes |
| `boutique-worker` | `sistema` | Las herramientas: Argo CD, Prometheus, Grafana, Istio, Kyverno, Chaos Mesh |
| `boutique-worker2` | `carga` | k6, y las pruebas de la tienda |
| `boutique-worker3`, `boutique-worker4` | `app` | La tienda |

En AKS, `sistema` y `carga` son una sola máquina, [porque la cuenta no da para más](../terraform/README.es.md#lo-que-azure-no-deja-y-lo-que-decidió). Allí la tienda tiene sus propias máquinas, con su CPU separada. En kind todos los nodos comparten la CPU del ordenador, así que el pool solo decide dónde va cada pod: **en kind se comprueba que los mecanismos funcionan, no cuánto dan**.

### Cómo se elige el nodo de un pod

El **scheduler** no mueve pods ya colocados. Con cada pod nuevo, primero **filtra** (descarta los nodos donde no cabe) y luego **puntúa** los que quedan. Aquí se le dirige con tres cosas:

- **`nodeSelector`:** regla simple y siempre obligatoria. El pod solo va a nodos con una etiqueta exacta (`pool: app`).
- **Taint:** marca de un nodo para repeler a los pods que no tengan permiso para entrar. Con `NoSchedule` impide colocar pods nuevos, pero deja los que ya estaban. Se pone al unirse el nodo, para que no se cuelen pods antes de tiempo.
- **Toleration:** el permiso del pod para entrar en un nodo con ese taint. **No obliga a ir**: por eso, para encerrar la tienda en `app`, va siempre con un `nodeSelector`. Sin él, 2 de los 11 pods acabaron en el nodo de las herramientas (fallo 32).

Las herramientas no piden ningún pool: caen en `sistema` porque los otros dos las repelen.

**Falla en silencio:** si ningún nodo pasa el filtro (una etiqueta mal escrita, falta la toleration), el pod nuevo se queda `Pending` y el antiguo sigue sirviendo. El cambio no llega a aplicarse, y nadie avisa.

## Mirarlo

Con un escenario en marcha (`python3 argocd/scenario.py up boutique-d`), que aquí es el D:

```sh
kubectl get nodes -L pool                                   # los nodos y su pool
kubectl get pods -A -o wide                                 # todos los pods, y en qué nodo está cada uno
kubectl get pods -n boutique-d --watch                      # los de la tienda, según cambian (Ctrl+C para salir)
kubectl describe node boutique-worker3                      # su taint, sus pods y cuánto tiene reservado
kubectl top nodes                                           # la CPU y la memoria que usan de verdad
kubectl top pods -n boutique-d --containers                 # lo mismo, por contenedor: server es la app, istio-proxy su proxy
```

Cuando algo no va:

```sh
kubectl describe pod -n boutique-d -l app=frontend          # al final, Events: por qué no arranca o no cabe
kubectl logs -n boutique-d deploy/frontend -c server        # lo que dice la app; con --previous, lo que dijo antes de morir
kubectl get events -n boutique-d --sort-by=.lastTimestamp   # lo que ha pasado, en orden
kubectl explain deployment.spec.replicas                    # qué es un campo de un YAML
```

| Lo que se ve | Qué significa |
|---|---|
| `Pending` | Ningún nodo lo acepta: no cabe, o le falta la toleration |
| `ImagePullBackOff` | No puede descargar su imagen |
| `CrashLoopBackOff` | Arranca y muere en bucle: Kubernetes espera cada vez más entre intentos, de 10 s a 5 min |
| `Running` y `1/2` en `READY` | Vive, pero uno de sus dos contenedores no está listo: no recibe tráfico |
| Código de salida 1, 143 o 137 | Error de la app; se le pidió parar (SIGTERM); se le mató (SIGKILL), por tardar en parar o por pasarse de memoria (`OOMKilled`) |

Las páginas web (la tienda, Grafana, Prometheus y Argo CD) están en el [README principal](../README.es.md#las-páginas-web).

## Lo que necesita

Docker, [kind](https://kind.sigs.k8s.io/docs/user/quick-start/#installing-from-release-binaries) 0.33.0, [kubectl](https://kubernetes.io/docs/tasks/tools/install-kubectl-linux/) 1.36, [Helm](https://helm.sh/docs/intro/install/) 4.3.2 y la [línea de órdenes de Cilium](https://docs.cilium.io/en/stable/gettingstarted/k8s-install-default/#install-the-cilium-cli) 0.20.3.

Y, una sola vez, dejar que Linux vigile más archivos a la vez. Sin esto, algunos pods fallan con `too many open files`:

```sh
printf 'fs.inotify.max_user_watches = 524288\nfs.inotify.max_user_instances = 512\n' | sudo tee /etc/sysctl.d/99-kind.conf
sudo sysctl --system
```

## Versiones

**Fijadas, nunca `latest`:** se escribe la versión exacta de Kubernetes, de los charts y de las imágenes. Así kind y AKS corren lo mismo, y nada cambia en silencio entre dos sesiones de medida.

Siguen a AKS, no a la última publicada ([ADR 0001](../docs/adr/0001-kubernetes-and-cilium-versions.md)): Kubernetes es el de AKS, y cada herramienta, una versión que funciona con él. La de cada chart está en [`argocd/tools`](../argocd/tools/templates).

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
