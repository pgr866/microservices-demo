# Local cluster (kind)

A [kind](https://kind.sigs.k8s.io) cluster with 1 control plane and 4 workers (each one a Docker container), in the three node pools of the AKS cluster ([node pools](#node-pools)), with [Cilium](https://cilium.io) as CNI and in place of kube-proxy, set up like the AKS cluster (Azure CNI Powered by Cilium): NetworkPolicies behave the same here and in Azure.

## Versions

Kubernetes and Cilium follow AKS, not the latest upstream release:

| | Version | Why |
|---|---|---|
| Kubernetes | 1.36.4 (`kindest/node`, by digest) | GA in AKS until June 2027, past the end of the experiment; the AKS cluster uses the same, with its patch (`terraform/cluster`). Istio 1.32 supports it. |
| Gateway API | 1.6.1 (its CRDs, by Argo CD in a session) | The version that Istio 1.32 is made for: the objects of the public entrance ([`entrance/`](../entrance/README.md)). |
| cert-manager | 1.21.3 (Helm chart v1.21.3, by Argo CD in a session) | The release that its authors give as tested with Kubernetes 1.33 to 1.36. The certificate of the entrance. |
| Cilium | 1.19.11 (Helm chart) | The minor that AKS runs on Kubernetes 1.36. Upstream tests 1.19 up to Kubernetes 1.35; Microsoft supports it on 1.36. |

They change by hand, together, and only when the AKS cluster changes ([ADR 0001](../docs/adr/0001-kubernetes-and-cilium-versions.md)). Renovate leaves the node image alone: each one is built for a kind release.

Tools, installed in the `PATH`:

| Tool | Version | Install |
|---|---|---|
| kind | 0.33.0 (the node image above is built for it) | [kind](https://kind.sigs.k8s.io/docs/user/quick-start/#installing-from-release-binaries) |
| kubectl | 1.36.x (at most one minor away from the cluster) | [kubectl](https://kubernetes.io/docs/tasks/tools/install-kubectl-linux/) |
| Helm | 4.3.2 | [Helm](https://helm.sh/docs/intro/install/) |
| Cilium CLI | 0.20.3 | [Cilium CLI](https://docs.cilium.io/en/stable/gettingstarted/k8s-install-default/#install-the-cilium-cli) |

With 4 nodes, the default inotify limits of most Linux distributions run out, and pods fail with `too many open files` ([kind known issue](https://kind.sigs.k8s.io/docs/user/known-issues/#pod-errors-due-to-too-many-open-files)). Raise them once on the host:

```sh
printf 'fs.inotify.max_user_watches = 524288\nfs.inotify.max_user_instances = 512\n' |
  sudo tee /etc/sysctl.d/99-kind.conf
sudo sysctl --system
```

## Use

```sh
./kind/up.sh                       # create the cluster and install Cilium
kubectl get nodes                  # context kind-boutique
kind delete cluster --name boutique
```

`up.sh` creates the cluster if it doesn't exist and installs or updates Cilium, so it can run again after changing `cilium-values.yaml`. Until Cilium is up, the nodes stay `NotReady` and CoreDNS `Pending`: there is no CNI to give pods an IP. On a new cluster each node downloads the images of Cilium on its own, five times over: on a slow connection, several minutes. Then the two replicas of CoreDNS can land on the first node that gets ready. CoreDNS only goes to the control plane and `sistema` (it tolerates neither `carga` nor `app`), so if both replicas share a node, `up.sh` deletes one of them, and its replacement goes to the other node (faults 12 and 32 of the [fault catalog](../docs/fault-catalog.md)). A restart of the Deployment wouldn't do: the old replicas, still terminating, push both new ones off their node.

**At rest,** between blocks, the cluster holds:

- Argo CD in `argocd`, on `sistema`, with one application applied by hand, `tools`, at `main`, and the five it holds, each `Synced` and `Healthy` ([Argo CD](#argo-cd)). They keep what follows as git says, and it can't be changed by hand:
  - Prometheus and Grafana in `monitoring`, on `sistema`, with [`observability/`](../observability/README.md) and k6's metrics accepted ([Prometheus and Grafana](#prometheus-and-grafana));
  - the namespace `k6` with its NetworkPolicy and scripts, and no Job ([`k6/`](../k6/README.md)), which each run uses;
  - Chaos Mesh in `chaos-mesh`, with no experiment ([Chaos Mesh](#chaos-mesh)): no namespace at rest is open to it, so it can't act on any;
  - metrics-server in `kube-system`, what the autoscaler reads and `kubectl top` shows, as AKS has its own ([metrics-server](#metrics-server)): no autoscaler anywhere;
- and nothing else: no session (neither Istio nor Kyverno, nor their CRDs or the ConfigMaps of `istiod`, nor the applications of the scenarios), no shop, no intruder or noisy neighbor ([`isolation/`](../isolation/README.md)), no Jobs of k6. `argocd/session.sh stop` leaves it so.

From a new cluster:

```sh
./kind/up.sh
helm install argocd argo/argo-cd --version 10.20.4 -n argocd --create-namespace -f kind/argocd-values.yaml --wait
kubectl apply -f argocd/projects.yaml -f argocd/tools.yaml      # Prometheus and Grafana, Chaos Mesh, k6 and metrics-server, within ~3 min
kubectl get applications -n argocd
```

After a reboot, the nodes start again with Docker, and the pods restart within a minute. If Docker only starts on demand (`docker.socket` enabled, `docker.service` not), `kubectl` alone gets `connection refused`, since it doesn't use Docker: run any Docker command first (`docker ps`), or start Docker at boot with `sudo systemctl enable docker.service`.

To check the network end to end (it deploys test pods to the `cilium-test-1` namespace, which stays afterwards):

```sh
cilium status
cilium connectivity test --test '!(l7|sni|tls|dns|fqdn|proxy)'
kubectl delete namespace cilium-test-1
```

The filter leaves out the tests that need the L7 proxy, which is disabled (see below). Run without it, each of those tests waits minutes for a policy that the agent rejects, and then fails.

## Images

The scenarios run the images of the registry, which the CD signs ([the note](../docs/notas/cd.md#the-images-of-the-registry-in-the-scenarios)), and the nodes download them. To try a change of a service before it goes to `main`, `load-images.sh` builds the production images from `src/` and loads them into the nodes as `boutique/<service>:local`, the names that [`kustomize/base`](../kustomize/README.md) uses:

```sh
./kind/load-images.sh             # build the 10 images and load them into the nodes
./kind/load-images.sh frontend    # only the services given
kubectl create namespace boutique && kubectl apply -k kustomize/base -n boutique
kubectl apply -k e2e -n boutique  # its tests, as in e2e/README.md
kubectl delete namespace boutique
```

The nodes are containers with their own container runtime, which can't see the images of the host's Docker, so `kind load docker-image` copies each image into every node. It copies them again on each run, even unchanged (with Docker's containerd image store, kind can't tell that a node already has them): after changing one service, pass only that one. The first build takes a few minutes; later ones reuse the Docker build cache.

## Node pools

kind has three node pools ([`cluster.yaml`](cluster.yaml)), each worker labeled with its pool, and tainted on the two pools of the experiment as it joins:

| Node | Pool | Taint | What runs there |
|---|---|---|---|
| `boutique-worker` | `sistema` | none | What tolerates neither of the others: Argo CD, Prometheus, Grafana, istiod, Kyverno, the controller of Chaos Mesh, the operator of Cilium, one replica of CoreDNS |
| `boutique-worker2` | `carga` | `pool=carga:NoSchedule` | The Jobs of [`k6/`](../k6/README.md) and the one of [`e2e/`](../e2e/README.md) |
| `boutique-worker3`, `boutique-worker4` | `app` | `pool=app:NoSchedule` | The shop, in every scenario, and the agent of Chaos Mesh |

```sh
kubectl get nodes -L pool
kubectl get pods -A -o wide --field-selector spec.nodeName=boutique-worker3
```

A `NoSchedule` taint keeps new pods that don't tolerate it off the node, and leaves the ones already there; a `NoExecute` taint also evicts them, at once or after the `tolerationSeconds` of their toleration. A toleration only lets a pod in: to send it to a pool it takes a `nodeSelector` (or node affinity) as well. The base of the overlays carries both for `app`; the pods of k6, for `carga`. With the toleration alone, 2 of the 11 pods of the shop went to `sistema`, and nothing said so (fault 32 of the [fault catalog](../docs/fault-catalog.md)).

The DaemonSets that must run on every node tolerate every `NoSchedule` taint: Cilium, `istio-cni` and node-exporter. A DaemonSet that doesn't counts as desired only the nodes it can run on, and reports itself complete (`kubectl get ds`: 1 desired, 1 ready, with five nodes).

In kind the pools separate where each pod goes, not the CPU: the five nodes are containers of the same machine and share its 8 CPU. The isolation of the measurement, machines of its own for the shop, only comes in AKS.

**AKS has two of them,** `app`, the same, and `carga`, a single machine without a taint where `sistema` goes too: the subscription gives 6 CPUs ([ADR 0017](../docs/adr/0017-three-machines-in-aks.md)). Nothing asks for `sistema`, and the toleration that k6 has for `carga` changes nothing where there is no taint, so the same files work in both.

## The scenarios

The overlays of [`kustomize/overlays`](../kustomize/README.md) (A to D, and the variants A0 and C′), each in the namespace it creates, `boutique-<overlay>`. Argo CD deploys them, with what they need ([a session](../argocd/README.md#a-session)): Istio, for all but A0, and Kyverno with its policies, which act only on B and D, by the labels of their namespaces. Every scenario lands on the two nodes of `app`, from the base ([node pools](#node-pools)).

With two scenarios under load and every tool, the host had ~2 GiB available of its 13.6 GiB: the four at once don't fit, two at a time do. The campaign has only the one it measures ([ADR 0008](../docs/adr/0008-scenarios-deployed-on-request.md)).

## Kyverno

[Kyverno](https://kyverno.io) checks each request against policies written as CEL expressions, as a webhook: the API server sends it the object and waits for its answer before storing it. It only runs in the namespaces of the security factor (scenarios B and D), labeled `security=on` ([`kyverno-values.yaml`](kyverno-values.yaml)): the API server doesn't call it for the others.

| | Version | Why |
|---|---|---|
| Kyverno | 1.20.0 (Helm chart 3.10.0) | The release the docs give as tested on Kubernetes 1.36 (1.34 to 1.37); they give no range for older ones. From 1.20, the old `ClusterPolicy` objects are no longer enforced: the policies are `ValidatingPolicy` (`policies.kyverno.io/v1`) |

In a session Argo CD installs it with these values, after Istio, and its policies after it ([a session](../argocd/README.md#a-session)). Only two of its four controllers run: the admission controller, which answers the API server, and the reports controller, which writes the PolicyReports; nothing uses the other two. With the three policies and the shop, they took 121-130 MiB of memory (143 MiB idle with all four).

[`kustomize/policies`](../kustomize/policies/kyverno-policies.yaml) has three policies, for what Pod Security Admission doesn't check: CPU and memory requests and limits in every container, images by digest, and no ServiceAccount token. Each also covers the pod template of Deployments and Jobs (`autogen`), so a Deployment that breaks one is refused at `kubectl apply`, not when its ReplicaSet creates pods. `kubectl get validatingwebhookconfigurations kyverno-resource-validating-webhook-cfg -o yaml` shows the webhook Kyverno registers for them, with its namespace selector and failure policy.

**Audit and Deny.** `validationActions: [Deny]` refuses the request; `[Audit]` lets it in and only records the failure (`[Audit, Warn]` also returns a warning to the client). Either way, the reports controller checks the objects already there in the background and writes one PolicyReport per object, ~35-50 s after it changes, with a `PolicyViolation` event on it:

```sh
kubectl get policyreports -n boutique-b                      # PASS / FAIL per object
kubectl get policyreport <name> -n boutique-b -o jsonpath='{range .results[*]}{.policy} {.result} {.message}{"\n"}{end}'
kubectl get events -n boutique-b --field-selector reason=PolicyViolation
```

**When Kyverno is down.** With `failurePolicy: Fail` (the policies' choice), the API server refuses a pod it can't check; with `Ignore`, it lets it in unchecked. A Kyverno that crashes keeps its webhooks, and the calls fail at once (`connection refused`) or after their 10 s timeout. A Kyverno scaled to 0 deletes them on the way out, and from then on nothing is checked, whatever the failure policy. What each choice does to a pod-kill is in the [fault catalog](../docs/fault-catalog.md) (fault 18).

**The signature of the CD.** A fourth policy, of another kind ([`verify-images.yaml`](../kustomize/policies/verify-images.yaml)), installed with the other three: for each image of a pod, the proxy of Istio included, Kyverno goes to its registry for its signature and lets it in only if it was made by the CD of `main` ([the note](../docs/notas/cd.md#kyverno-asking-for-the-signature)). In B and D it refuses the images built here. Its «no» names each image that isn't signed, and why: «no matching attestations» if there is no signature for that digest, «expected SAN … got …» if it is of somebody else.

## Istio

[Istio](https://istio.io) in sidecar mode: each new pod of a namespace labeled `istio-injection=enabled` gets one more container, the proxy (Envoy), and all the traffic of the pod goes in and out through it. `istiod` is the control plane: it gives each proxy its config and its certificate. The proxy is added only when a pod is created, so labeling a namespace with the shop running takes a restart of every Deployment.

| | Version | Why |
|---|---|---|
| Istio | 1.32.0 (Helm charts `base`, `cni` and `istiod`) | Supported on Kubernetes 1.33 to 1.37, until ~June 2027, past the campaign. Installed with Helm, the same charts and values that will go to AKS, not the AKS add-on |

In a session Argo CD installs the three with these values, the CRDs first ([a session](../argocd/README.md#a-session)). The charts moved: the repo of older docs, `https://istio-release.storage.googleapis.com/charts`, stops at 1.30.8. [`istiod-values.yaml`](istiod-values.yaml) has the reasons of each value. Each pod of the shop then shows `2/2` in `kubectl get pods`, and its spec two init containers: `istio-validation`, which checks that the redirection is in place and exits, and `istio-proxy`, which keeps running (`restartPolicy: Always`): a native sidecar, which the kubelet starts before the app, holding the app until the proxy is ready, and stops after it. The kubelet's HTTP and gRPC probes are rewritten to the proxy's agent (`port: 15020`, `/app-health/<container>/...`), which checks the app from inside the pod.

**istio-cni.** The proxy needs the traffic of the pod redirected to it, a few iptables rules in the network namespace of the pod. Without `istio-cni`, an init container of each pod, `istio-init`, writes them, and for that it adds `NET_ADMIN` and `NET_RAW` and runs as root: Pod Security Admission at `restricted` rejects it. With it, a DaemonSet writes them as each pod is created, chained after Cilium in the CNI config of each node (`/etc/cni/net.d/05-cilium.conflist`, which `cni.exclusive: false` lets it edit), and the pod's own containers run as user 1337 with every capability dropped.

`istiod` writes the root certificate of the mesh into a ConfigMap of every namespace (`istio-ca-root-cert`, and `istio-ca-crl`), and nothing deletes them when it goes: `argocd/session.sh stop` does.

**The pods of k6.** The Job of [`e2e/`](../e2e/README.md) gets a proxy too, as do those of [`k6/`](../k6/README.md) in the namespace `k6`, labeled for the mesh, and their own NetworkPolicies let them out to `istiod` (port 15012), where the proxy gets its certificate and config. Without that rule the proxy never gets ready, and, as a native sidecar, it holds the app: the e2e Job stayed `Init:1/2`, k6 never started, and the proxy logged `dial tcp <istiod>:15012: i/o timeout` (fault 13 of the [fault catalog](../docs/fault-catalog.md)).

### What the proxy sees and does

The proxy has to see the ClusterIP of a Service, not the IP of a pod that Cilium already chose: then it knows the service, and balances and cuts each request itself. With the IP of the pod it still knows the services that listen on the port of their Service, and not `frontend`, which doesn't: D then serves no page, with everything green ([tried on 2026-12-05](../docs/notas/azure-session.md#broken-on-purpose)). Cilium resolves Services at the socket only for host-network processes (`socketLB.hostNamespaceOnly`, [Cilium settings](#cilium-settings)), so inside a pod the app's connection still goes to the ClusterIP, and the proxy's go to the pods.

With socket load balancing in the pod, the app would show a pod IP, and the proxy would pass its traffic through to that pod with no balancing and no circuit breaker, without any error. The proxy's admin API (`pilot-agent request`, in the `istio-proxy` container) shows its view of each service: `clusters` gives each endpoint with its requests, errors and health (`failed_outlier_check` when ejected), and `stats` the counters of each service, which [`istiod-values.yaml`](istiod-values.yaml) keeps (Istio drops most of them by default), and `config_dump` the whole config:

```sh
kubectl exec -n boutique-c <frontend pod> -c istio-proxy -- pilot-agent request GET clusters | grep 'outbound|3550||productcatalogservice' | grep -E 'rq_total|rq_error|health_flags'
kubectl exec -n boutique-c <frontend pod> -c istio-proxy -- pilot-agent request GET stats | grep 'outbound|3550||productcatalogservice'
```

Envoy balances each request, not each connection: with two replicas of `productcatalogservice`, the proxy of `frontend` sent 3464 and 3449 requests to each in a minute, where without the mesh one replica got all of them (fault 14 of the [fault catalog](../docs/fault-catalog.md)).

**No retries.** By default the proxy of the client retries a call twice on a failed connection, a refused stream or an `Unavailable` answer (to another replica if there is one), and the proxy of the server retries twice towards its own app if the app resets the connection before it takes the request. [`istiod-values.yaml`](istiod-values.yaml) turns both off for the whole mesh. It takes no restart: istiod pushes the new routes to every proxy. Each route of the config dump then has no `retry_policy`:

```sh
kubectl exec -n boutique-c <frontend pod> -c istio-proxy -- pilot-agent request GET config_dump | grep -c '"retry_policy"'   # 0
```

### The circuit breaker

Two files for `productcatalogservice`, the service of E2 and E2b:

- [`circuit-breaker.yaml`](../kustomize/components/resilience/circuit-breaker.yaml), part of the resilience factor (C and D): a `DestinationRule` that makes each client's proxy eject a replica after five failures in a row, for 30 s the first time (60 s the second, and so on), never more than half of them, and keep at most 100 requests open to the service. Without it is C′.
- [`timeout-catalog.yaml`](../kustomize/components/mesh/timeout-catalog.yaml), the same in the four scenarios: a `VirtualService` that gives each call to the catalog 1 s. With the 1 s to open a connection of [`istiod-values.yaml`](istiod-values.yaml), the proxy gives up on a replica that drops its packets before `frontend`'s deadline of 5 s, and counts it as a failure; if `frontend` gives up first, the proxy only sees the request cancelled.

The proxy of each client decides on its own: `frontend`'s and `recommendationservice`'s, which also calls the catalog, each eject the replica after their own failures. An ejection shows in the proxy of the client, while Kubernetes still has the replica ready and in the Service:

```sh
kubectl exec -n boutique-c <frontend pod> -c istio-proxy -- pilot-agent request GET clusters | grep 'outbound|3550||productcatalogservice' | grep health_flags
kubectl exec -n boutique-c <frontend pod> -c istio-proxy -- pilot-agent request GET stats | grep 'outbound|3550||productcatalogservice' | grep -E 'ejections_(active|enforced_total)|rq_timeout|connect_(fail|timeout)|pending_overflow'
```

```text
outbound|3550||productcatalogservice.boutique-c.svc.cluster.local::10.244.1.231:3550::health_flags::healthy
outbound|3550||productcatalogservice.boutique-c.svc.cluster.local::10.244.2.177:3550::health_flags::/failed_outlier_check
```

The counters are kept since the proxy started: two readings, before and after, give what a test did. The proxy applies a new `DestinationRule` or `VirtualService` a few seconds after `kubectl apply`, with no restart; `config_dump` shows it in the cluster (`outlier_detection`, `circuit_breakers`, `connect_timeout`) and the route (`timeout`) of the service.

## Argo CD

[Argo CD](https://argo-cd.readthedocs.io) deploys in the cluster what git says, and keeps it so: the tools at rest, and in a session what the scenarios need and the scenarios themselves. What it deploys, from where, how far it reaches and how a session goes are in [`argocd/`](../argocd/README.md); here, only its install, in the namespace `argocd`, on `sistema`. [`argocd-values.yaml`](argocd-values.yaml) has the reasons of each value. Part of the cluster at rest ([use](#use)).

| | Version | Why |
|---|---|---|
| Argo CD | 3.6.4 (Helm chart 10.20.4) | The latest on 2026-12-02. Its documentation gives 3.6 as tested on Kubernetes 1.34 to 1.37. It renders with its own Kustomize (5.8.3) and Helm (4.3.2): the six overlays, `observability/` and `k6/` came out byte by byte as with `kubectl` 1.36 (Kustomize 5.8.1) |

```sh
helm repo add argo https://argoproj.github.io/argo-helm
helm install argocd argo/argo-cd --version 10.20.4 -n argocd --create-namespace -f kind/argocd-values.yaml --wait
kubectl apply -f argocd/projects.yaml -f argocd/tools.yaml
kubectl port-forward -n argocd svc/argocd-server 8080:80 &              # http://localhost:8080, only to look, no password

argocd/session.sh stop                                                  # if there is one
kubectl delete application tools -n argocd                              # with Prometheus, Chaos Mesh and k6
helm uninstall argocd -n argocd --wait && kubectl delete namespace argocd
kubectl get crd -o name | grep 'argoproj.io' | xargs kubectl delete
```

The image is 214 MB, all of it in the first pod: on a slow connection the install runs out of its 5 min (`--timeout 15m`). Deleting `tools` deletes the history of Prometheus too; to take Argo CD away and leave the tools running, each application first loses the note that has it delete what it holds (`kubectl patch application <name> -n argocd --type merge -p '{"metadata":{"finalizers":null}}'`).

**What it costs.** ~200 MiB with nothing to deploy, and ~690 MiB with every tool and the six scenarios: ~460 of them the controller, which keeps in memory each object it may have to compare, the definitions (CRDs) of the tools above all. While a run measures, it only compares: 0.035 CPU on average and no sync at all ([`docs/notas/argocd.md`](../docs/notas/argocd.md)).

**The API server grows with the sessions,** more than with the scenarios deployed (over the 47 of the pilot it stayed at 1.4 to 1.6 GiB). Each start and stop creates and deletes 37 kinds of objects (the CRDs of Istio and Kyverno), and after four of them in an hour the API server had gone from ~1.1 to ~2.4 GiB, and didn't give it back. With two scenarios under load the machine was then out of memory, and the median page went from 28 to 50 ms, without a single error to tell. Argo CD watching every kind of object only adds ~60 MiB to it. Its kubelet starts it again in a few seconds, with ~1 GiB:

```sh
docker exec boutique-control-plane sh -c 'crictl stop $(crictl ps --name kube-apiserver -q)'
free -m                                                     # before two scenarios at once, 5 GiB available
```

**Nothing else on the machine while it measures.** The nodes of kind are containers of it, and whatever runs outside them takes CPU from the shop: a video in the browser, ~2 of the 8 CPUs, took the slowest pages of C from 38 to 63 ms with no one to say it (fault 52). `systemd-cgtop /` shows what the desktop uses (`user.slice`): 0.2 to 0.4 CPU in a quiet one.

**What it needs from outside.** GitHub, every 2 to 3 min, and the repositories of the charts, the first time. Without them nothing that is deployed changes: the applications say `Unknown` until they are back.

## Prometheus and Grafana

[kube-prometheus-stack](https://github.com/prometheus-community/helm-charts/tree/main/charts/kube-prometheus-stack): Prometheus and its operator, kube-state-metrics, node-exporter and Grafana, in the namespace `monitoring`, on the `sistema` node (node-exporter, a DaemonSet, on every node). [`prometheus-values.yaml`](prometheus-values.yaml) has the reasons of each value; [`observability/`](../observability/README.md), what Prometheus reads beyond the chart, the queries of the experiment and the dashboards. Part of the cluster at rest ([use](#use)).

| | Version | Why |
|---|---|---|
| kube-prometheus-stack | 94.3.0 (Helm chart, in [`argocd/tools`](../argocd/tools/templates/kube-prometheus-stack.yaml)) | The latest on 2026-12-01. Its kube-state-metrics, 2.20.0, is the release built for Kubernetes 1.36 (client-go 1.36 in its compatibility matrix); its operator, 0.95.2, uses client-go 1.37 and needs Kubernetes 1.25 or later. Prometheus 3.16.0, Grafana 13.3.2, node-exporter 1.13.1 |

Argo CD keeps it, with `observability/` after it, which needs the CRDs of its operator (`ServiceMonitor`, `PodMonitor`, `PrometheusRule`...): a change goes in git ([`argocd/README.md`](../argocd/README.md#at-rest)). By hand, in a cluster without Argo CD:

```sh
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm install kube-prometheus-stack prometheus-community/kube-prometheus-stack --version 94.3.0 -n monitoring --create-namespace -f kind/prometheus-values.yaml --wait
kubectl apply -k observability

kubectl delete -k observability
helm uninstall kube-prometheus-stack -n monitoring --wait && kubectl delete namespace monitoring
kubectl get crd -o name | grep 'monitoring.coreos.com' | xargs kubectl delete
```

The chart keeps its CRDs on uninstall, hence the last line.

To look at them, from the host:

```sh
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090 &       # http://localhost:9090
kubectl port-forward -n monitoring svc/kube-prometheus-stack-grafana 3000:80 &       # http://localhost:3000, as a viewer, no password
```

`http://localhost:9090/targets` lists every target with its last scrape: each must be up ([`observability/README.md`](../observability/README.md#check-the-targets)). Grafana opens as a viewer with no password, through the port-forward only, and has no admin. The dashboards are read-only: a change goes in their JSON, in git, and Grafana takes it within a minute of Argo CD applying it, also the first time, with Grafana already running.

**What it reads, and what it costs.** Six sources, without instrumenting the code: cAdvisor in each kubelet, kube-state-metrics, the API server, the agent of Cilium (9962, [`cilium-values.yaml`](cilium-values.yaml)), `istiod` and the proxy of every pod of the mesh (15090), and Kyverno. Of each, only the series that a rule, a dashboard or a script reads, by a list of what to keep: ~1,500 with the shop alone, and ~2,500 more for a scenario under load, where the defaults of the chart gave ~54,000 and ~23,000. Their number is what its memory depends on, and those of a deleted pod stay in it for two or three hours ([`docs/notas/argocd.md`](../docs/notas/argocd.md)). A query over a metric that isn't in the lists comes back empty: add it there first.

**The proxies of B and D.** Their NetworkPolicies let Prometheus in on 15090 only (`allow-prometheus`), and the Job of `e2e/` carries the same rule, as does the namespace `k6`: without it, every target of the namespace stays down and its queries come back empty, with no error (fault 33 of the [fault catalog](../docs/fault-catalog.md)).

**k6 writes, Prometheus doesn't read it.** A run of k6 is a process that ends with it: k6 pushes its own metrics to Prometheus every 5 s (remote write), which `enableRemoteWriteReceiver` in [`prometheus-values.yaml`](prometheus-values.yaml) accepts, from any pod that reaches port 9090; only the NetworkPolicy of the namespace `k6` lets it out there. They are labeled with the scenario under test, the run and the role ([`k6/README.md`](../k6/README.md#in-prometheus)). A run of the load and the witness adds ~250 to 340 series, whatever its rate ([`docs/notas/load.md`](../docs/notas/load.md)).

## Chaos Mesh

[Chaos Mesh](https://chaos-mesh.org) provokes the faults of the campaign, each one an object of the API: the experiments, and the script that provokes one in a run, are in [`chaos/`](../chaos/README.md). Its controller runs on `sistema`, and its agent, a privileged DaemonSet that enters the network of the pods of its node, only on the two nodes of `app`. [`chaos-mesh-values.yaml`](chaos-mesh-values.yaml) has the reasons of each value. Part of the cluster at rest ([use](#use)), with no experiment.

| | Version | Why |
|---|---|---|
| Chaos Mesh | 2.8.9 (Helm chart, in [`argocd/tools`](../argocd/tools/templates/chaos-mesh.yaml)) | The latest on 2026-12-02, of the 2.8 series, supported on Kubernetes 1.35 to 1.37 (its end-to-end tests cover 1.35 and 1.37, the oldest and the newest) |

Argo CD keeps it. Its chart makes up new certificates each time it is rendered, with every commit, so its application leaves them as they are in the cluster: otherwise a commit that only touched a text restarted the controller and the agents (fault 45). By hand, in a cluster without Argo CD:

```sh
helm repo add chaos-mesh https://charts.chaos-mesh.org
helm install chaos-mesh chaos-mesh/chaos-mesh --version 2.8.9 -n chaos-mesh --create-namespace -f kind/chaos-mesh-values.yaml --wait
kubectl get ds -n chaos-mesh                          # 2 desired, the nodes of app: 1 is the agent on sistema (fault 39)

kubectl get $(kubectl api-resources --api-group=chaos-mesh.org --verbs=list -o name | paste -sd,) -A     # none may be left
helm uninstall chaos-mesh -n chaos-mesh --wait && kubectl delete namespace chaos-mesh
kubectl get crd -o name | grep 'chaos-mesh.org' | xargs kubectl delete
```

Helm keeps the 23 CRDs on uninstall, hence the last line. An experiment left there would have no controller to end it: its rule would stay in the pods, and its finalizer would hold its namespace (fault 42).

**How far it reaches.** The controller only picks pods of a namespace with the annotation `chaos-mesh.org/inject: enabled`, which the overlays of A to D and C′ give theirs. Nothing at rest has it. It is a rule of the controller, not of Kubernetes, which would let it delete any pod and read any Secret:

```sh
kubectl get ns -o custom-columns='NAME:.metadata.name,CHAOS:.metadata.annotations.chaos-mesh\.org/inject'
kubectl auth can-i delete pods -n kube-system --as=system:serviceaccount:chaos-mesh:chaos-controller-manager     # yes
```

**What it costs.** ~65 MiB idle, up to 90 MiB for the controller and 45 MiB for each agent after an hour of runs, next to two scenarios under load ([`docs/notas/chaos.md`](../docs/notas/chaos.md)).

## metrics-server

[metrics-server](https://github.com/kubernetes-sigs/metrics-server) asks the kubelet of each node, every 15 s, how much CPU and memory each container is using, keeps only the last reading, and gives it through the API server (`metrics.k8s.io`). The autoscaler of a Deployment (HPA) reads it there, and so does `kubectl top`. Nothing of the experiment reads it: Prometheus has its own readings. Only the demo of the autoscaler does ([`autoscaling/`](../autoscaling/README.md)). Part of the cluster at rest ([use](#use)), on `sistema`.

| | Version | Why |
|---|---|---|
| metrics-server | 0.8.0 (Helm chart 3.13.0, in [`argocd/tools`](../argocd/tools/templates/metrics-server.yaml)) | The one that AKS brings, which it had in the first session ([`azure/answers/`](../azure/answers/)) |

**Only in kind.** AKS installs its own in every cluster, and a second one would fight it for the same API: Argo CD installs it only where `aks` is false, and the CI looks that it is so. With it, kind is a little closer to AKS, which also scrapes each kubelet every 15 s.

**In `kube-system`, as in AKS, and with a project of its own** ([`argocd/projects.yaml`](../argocd/projects.yaml)): its chart binds it to a role of `kube-system` that lets it read how the API server signs the requests it passes on, so it has to write there. Its project may write only the kinds the chart has. [`metrics-server-values.yaml`](metrics-server-values.yaml) has the reasons of each value: the kubelets of kind serve their port with a certificate that nothing in the cluster signed, and without `--kubelet-insecure-tls` it reads nothing (fault 70).

```sh
kubectl top nodes
kubectl top pods -n boutique-d --containers          # the app and its proxy, each on its own
kubectl get apiservice v1beta1.metrics.k8s.io         # True: the API server reaches it
```

**While it is down, nothing that asks the API server for everything it serves gets a full answer.** A namespace waits to be deleted until it does (fault 70): with it down, `argocd/scenario.py down` would wait. Argo CD brings it back in seconds; a restart of the cluster brings it back with the others.

**What it costs:** 3m of CPU and 63 MiB, which it reserves.

## Cilium settings

The reasons are in [`cilium-values.yaml`](cilium-values.yaml). In short:

- **kube-proxy replacement**, as in AKS: Cilium resolves Services with eBPF. The agent reaches the API server at the control plane container, since without kube-proxy the `kubernetes` Service doesn't work until Cilium is up.
- **Native routing**, no tunnel, as in AKS. Each node routes the pod range of the others (`docker exec boutique-worker ip route`).
- **Ready for the Istio sidecars:** socket load balancing only for host-network processes (`socketLB.hostNamespaceOnly`) and a CNI config that `istio-cni` can chain onto (`cni.exclusive: false`). Without the first, the sidecar only sees pod IPs, and the calls to `frontend` skip the mesh, without any error: D refuses them, as B would.
- **No Hubble and no L7 policies:** in AKS both come with ACNS, which isn't used. L7 is Istio's job.
- **The agent's metrics on 9962**, for Prometheus: the packets dropped by reason and direction, per node.

What differs from AKS: IPAM (here Kubernetes hands each node a range from `podSubnet`; AKS uses Azure CNI Overlay) and the node size. To compare in the first Azure session: `kubectl -n kube-system get configmap cilium-config -o yaml` on both clusters.
