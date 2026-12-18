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

- the shop deployed by hand in `boutique` from [`kubernetes-manifests/`](../kubernetes-manifests/README.md), one replica per service, on the two nodes of `app`, with no labels on its namespace and no NetworkPolicy, `LimitRange` or quota;
- Argo CD in `argocd`, on `sistema`, with one application applied by hand, `tools`, at `main`, and the five it holds, each `Synced` and `Healthy` ([Argo CD](#argo-cd)). They keep what follows as git says, and it can't be changed by hand:
  - Prometheus and Grafana in `monitoring`, on `sistema`, with [`observability/`](../observability/README.md) and k6's metrics accepted ([Prometheus and Grafana](#prometheus-and-grafana));
  - the namespace `k6` with its NetworkPolicy and scripts, and no Job ([`k6/`](../k6/README.md)): a tool of the cluster that doesn't touch the shop, which each run uses;
  - Chaos Mesh in `chaos-mesh`, with no experiment ([Chaos Mesh](#chaos-mesh)): no namespace at rest is open to it, so it can't act on any;
  - metrics-server in `kube-system`, what the autoscaler reads and `kubectl top` shows, as AKS has its own ([metrics-server](#metrics-server)): no autoscaler anywhere;
- and nothing else: no session (neither Istio nor Kyverno, nor their CRDs or the ConfigMaps of `istiod`, nor the applications of the scenarios), no namespace of a scenario, no intruder or noisy neighbor ([`isolation/`](../isolation/README.md)), no lab pods, no Jobs of k6. `argocd/session.sh stop` leaves it so.

From a new cluster:

```sh
./kind/up.sh && ./kind/load-images.sh
kubectl create namespace boutique && kubectl apply -n boutique -f kubernetes-manifests/
helm install argocd argo/argo-cd --version 10.20.4 -n argocd --create-namespace -f kind/argocd-values.yaml --wait
kubectl apply -f argocd/projects.yaml -f argocd/tools.yaml      # Prometheus and Grafana, Chaos Mesh, k6 and metrics-server, within ~3 min
kubectl get applications -n argocd
kubectl apply -k e2e -n boutique                                # then as in e2e/README.md
```

After a reboot, the nodes start again with Docker, and the pods restart within a minute. The shop takes a few more: with no mesh, a service whose calls failed meanwhile waits up to two minutes between attempts to connect again (fault 4), and the e2e Job fails at the order (504) with every pod ready. Run it again. If Docker only starts on demand (`docker.socket` enabled, `docker.service` not), `kubectl` alone gets `connection refused`, since it doesn't use Docker: run any Docker command first (`docker ps`), or start Docker at boot with `sudo systemctl enable docker.service`.

To check the network end to end (it deploys test pods to the `cilium-test-1` namespace, which stays afterwards):

```sh
cilium status
cilium connectivity test --test '!(l7|sni|tls|dns|fqdn|proxy)'
kubectl delete namespace cilium-test-1
```

The filter leaves out the tests that need the L7 proxy, which is disabled (see below). Run without it, each of those tests waits minutes for a policy that the agent rejects, and then fails.

## Images

The services run the production images built from `src/`, not Google's:

```sh
./kind/load-images.sh             # build the 10 images and load them into the nodes
./kind/load-images.sh frontend    # only the services given
```

Each image is tagged `boutique/<service>:local`, for the shop by hand of [`kubernetes-manifests/`](../kubernetes-manifests) and the labs: the scenarios run those of the registry, which the CD signs ([the note](../docs/notas/cd.md#the-images-of-the-registry-in-the-scenarios)), and the nodes download them. The nodes are containers with their own container runtime, which can't see the images of the host's Docker, so `kind load docker-image` copies each image into every node. It copies them again on each run, even unchanged (with Docker's containerd image store, kind can't tell that a node already has them): after changing one service, pass only that one. The first build takes a few minutes; later ones reuse the Docker build cache.

## Watch the shop

[`watch/`](watch/watch.js) is a single user, a k6 pod in the namespace of the shop, on the `carga` node, who loads a product page ten times a second and prints a line each time the answer changes. A tool for the hand experiments, with which faults 1 to 34 were measured; the user who watches in the campaign is [`k6/witness.js`](../k6/README.md), apart. It shows how long the shop was down, as a user saw it, while a pod is deleted, rolled out or scaled:

```sh
kubectl apply -k kind/watch -n boutique
kubectl logs -f watch -n boutique          # Ctrl+C stops reading; the pod keeps watching
kubectl delete -k kind/watch -n boutique
```

```text
19:00:14.192  200
19:00:24.270  latency  p50 9 ms  p95 12 ms  max 46 ms  (91 requests)
19:00:34.979  503  after 20.8 s of 200 (186 requests)
19:00:35.992  200  after 1.0 s of 503 (10 requests)
```

`BASE_URL` (`http://frontend` in [`pod.yaml`](watch/pod.yaml)) goes through the DNS of the cluster, and k6 keeps each answer for 5 minutes. To watch a DNS failure as a user from outside the cluster sees it, who never asks CoreDNS, give it the ClusterIP of `frontend` instead:

```sh
kubectl kustomize kind/watch |
  sed "s|value: http://frontend|value: http://$(kubectl get svc frontend -n boutique -o jsonpath='{.spec.clusterIP}')|" |
  kubectl apply -n boutique -f -
```

Each line with a status is the time (UTC, like the logs of the services) of the first request that got a new answer. `0` means no HTTP answer at all, with the error. Every 10 s, a `latency` line gives the median, the 95th percentile and the slowest of the requests of those 10 s, whatever their answer. The page needs `productcatalogservice`, `currencyservice` and `cartservice`; without `adservice` or `recommendationservice` it still answers 200. It is a tool for these hand experiments, not the measurement of the campaign: with a single user, a hung request delays the next ones, and fewer requests make it into the 10 s.

## Load the shop

[`load/`](load/load.js) is k6 at a constant arrival rate, on the `carga` node: `RATE` page loads a second (50 in [`pod.yaml`](load/pod.yaml)), half of them the home page and half a product page, however long the shop takes to answer. It prints nothing: the watch pod shows what a user sees meanwhile. Like the watch, a tool for the hand experiments, a pod in the namespace of the shop that runs until deleted; the load of the campaign, with its mix of pages, its warm-up and duration and its metrics in Prometheus, is [`k6/`](../k6/README.md).

```sh
kubectl apply -k kind/load -n boutique
kubectl delete -k kind/load -n boutique
```

At 50 page loads a second, `frontend` can't keep up within the CPU limit of the manifests (200m): on 2026-11-29 the user's median went to ~200 ms (fault 7 of the [fault catalog](../docs/fault-catalog.md)). Where the latency isn't the point, as in the resilience block, a lower rate keeps it out of the way:

```sh
kubectl kustomize kind/load | sed 's/value: "50"/value: "20"/' | kubectl apply -n boutique -f -
```

With Prometheus installed ([Prometheus and Grafana](#prometheus-and-grafana)), the dashboard of each scenario shows them. By hand, the CPU each container uses, and the periods its limit throttled, are in the cAdvisor metrics of the kubelet of its node (`kubectl get pods -o wide`), counted since the container started: two readings a minute apart give the rate. cAdvisor refreshes them every 10-15 s, so the time between two readings is that of their samples, the last field of each line (in ms), not that of the two commands: with the time of the commands, `frontend` seemed to use 243m with a limit of 200m. The CPU limit works in periods of 100 ms: a container with a limit of 200m may use 20 ms of CPU in each, across all its threads, and once it has, it waits for the next period.

```sh
kubectl get --raw /api/v1/nodes/boutique-worker3/proxy/metrics/cadvisor |
  grep -E 'container_cpu_(usage_seconds|cfs_periods|cfs_throttled_periods)_total' | grep 'pod="frontend'
```

## Lab pods

[`lab/`](lab/) holds the pods, patches and policies of the hand experiments of the [resources](../docs/notas/resources.md), [scheduling](../docs/notas/scheduling.md), [network](../docs/notas/network.md), [resilience](../docs/notas/resilience.md), [security](../docs/notas/security.md), [mesh](../docs/notas/mesh.md), [mesh with security](../docs/notas/mesh-security.md) and [scenarios](../docs/notas/scenarios.md) blocks, which run in a namespace of their own unless the table says `-n boutique`. The faults they provoke are in the [fault catalog](../docs/fault-catalog.md).

```sh
kubectl create namespace lab
kubectl apply -n lab -f kind/lab/qos.yaml
kubectl delete namespace lab               # removes everything the lab created
```

| File | What it does |
|---|---|
| [`qos.yaml`](lab/qos.yaml) | One pod per QoS class on `boutique-worker2`, each holding a fixed amount of memory |
| [`redis-fill.yaml`](lab/redis-fill.yaml) | Fills `redis-cart` of the `boutique` namespace with fake carts until the pod is deleted |
| [`big.yaml`](lab/big.yaml) | Three pods that request 4 CPU each, one per worker: a fourth replica stays `Pending` |
| [`quota.yaml`](lab/quota.yaml) | A `LimitRange` and a `ResourceQuota` for the namespace |
| [`pools.yaml`](lab/pools.yaml) | Three stand-ins for k6 against a tainted `carga` pool: with a toleration, with node affinity, with both ([node pools](#node-pools)) |
| [`noexecute.yaml`](lab/noexecute.yaml) | A pod on `boutique-worker2` that tolerates a `NoExecute` taint for 30 s |
| [`anti-affinity.yaml`](lab/anti-affinity.yaml) | A patch: never two pods of `productcatalogservice` on the same node |
| [`spread.yaml`](lab/spread.yaml) | A patch for any Deployment: its pods spread over the workers, at most one more on any of them |
| [`resilience.yaml`](lab/resilience.yaml) | A patch for any of the ten services: two replicas spread over the workers and a 5 s `preStop` pause ([the resilience factor](#the-resilience-factor-by-hand)) |
| [`startup-cartservice.yaml`](lab/startup-cartservice.yaml), [`startup-adservice.yaml`](lab/startup-adservice.yaml), [`startup-frontend.yaml`](lab/startup-frontend.yaml), [`startup-currencyservice.yaml`](lab/startup-currencyservice.yaml) | Patches: a startup probe that checks every second, instead of the initial delays of the other two probes ([probes on a restart](#probes-on-a-restart)) |
| [`pdb.yaml`](lab/pdb.yaml) | A `PodDisruptionBudget` that keeps at least one pod of `productcatalogservice` through evictions (`kubectl apply -n boutique`) |
| [`headless.yaml`](lab/headless.yaml) | A headless Service for `productcatalogservice`: the DNS gives the IP of each pod instead of a fixed one (`-n boutique`) |
| [`netpol-gray.yaml`](lab/netpol-gray.yaml) | A gray failure by hand: no one may reach the pods labeled `fault=gray`, which stay `Ready`. Only without other policies (`-n boutique`) |
| [`cnp-gray.yaml`](lab/cnp-gray.yaml) | The same as a `CiliumNetworkPolicy` that denies, for when NetworkPolicies already let the pod in (`-n boutique`) |
| [`api-client.yaml`](lab/api-client.yaml) | A pod with the ServiceAccount of `productcatalogservice` and its token, and curl to call the API server with it ([RBAC](#rbac-and-the-token-of-a-pod), `-n boutique`) |
| [`role-too-broad.yaml`](lab/role-too-broad.yaml) | A Role that reads Secrets and execs into pods, bound to that ServiceAccount, and a fake Secret for it to read (`-n boutique`) |
| [`security.yaml`](lab/security.yaml) | A patch for any of the eleven Deployments: the pod side of the security factor ([the security factor](#the-security-factor-by-hand)) |
| [`over-limits.yaml`](lab/over-limits.yaml) | Two pods that meet Pod Security and Kyverno: one over the CPU a container may have in the `LimitRange` of the security factor, one within it but over what the quota has left ([the scenarios](#the-scenarios), server dry run) |

The hand experiments also apply, with `-n boutique`, the files that the components of the scenarios ([`kustomize/components`](../kustomize/README.md)) and the policies of the cluster ([`kustomize/policies`](../kustomize/policies/kustomization.yaml)) hold as whole objects: they moved there from `lab/` in Tasks 8 and 13, and that is their only copy. The patches of the factors stay here, in the shape `kubectl patch` takes; the components have the same patches in the shape Kustomize takes.

| File | What it does |
|---|---|
| [`kyverno-policies.yaml`](../kustomize/policies/kyverno-policies.yaml) | Three Kyverno policies for the namespaces labeled `security=on`: requests and limits, images by digest, no ServiceAccount token ([Kyverno](#kyverno); they have no namespace of their own) |
| [`pdb-shop.yaml`](../kustomize/components/resilience/pdb-shop.yaml) | A `PodDisruptionBudget` for each of the ten services, only with two replicas (`-n boutique`) |
| [`netpol-deny-all.yaml`](../kustomize/components/security/netpol-deny-all.yaml) | A NetworkPolicy that closes every pod of the namespace, in and out, DNS included (`-n boutique`) |
| [`netpol-shop.yaml`](../kustomize/components/security/netpol-shop.yaml) | The NetworkPolicies the shop needs under it: DNS and `istiod` for every pod, and who may call each service, on which port (`-n boutique`) |
| [`quota-shop.yaml`](../kustomize/components/security/quota-shop.yaml) | The `LimitRange` of `quota.yaml` and a `ResourceQuota` sized for the shop with two replicas, one pod more per Deployment and the test pods, each with its Istio proxy (`-n boutique`) |
| [`circuit-breaker.yaml`](../kustomize/components/resilience/circuit-breaker.yaml) | The circuit breaker of the mesh for `productcatalogservice`: ejects a replica that fails five requests in a row ([the circuit breaker](#the-circuit-breaker), `-n boutique`) |
| [`timeout-catalog.yaml`](../kustomize/components/mesh/timeout-catalog.yaml) | A deadline of 1 s for each call to `productcatalogservice`, set by the proxy of the client ([the circuit breaker](#the-circuit-breaker), `-n boutique`) |
| [`mtls-strict.yaml`](../kustomize/components/security/mtls-strict.yaml) | mTLS `STRICT` for the namespace: the proxies refuse plain text ([mTLS](#mtls), `-n boutique`) |
| [`authz-shop.yaml`](../kustomize/components/security/authz-shop.yaml) | Who may call each service, by ServiceAccount, checked by the proxy of the pod that is called; nothing else gets in ([who may call each service](#who-may-call-each-service), `-n boutique`) |

The intruders of the network, security and mesh blocks are now those of E3, in [`isolation/`](../isolation/README.md), which is their only copy: [`e3-intruder.yaml`](../isolation/e3-intruder.yaml) has a pod no rule allows, with `redis-cli`, `nslookup` and `nc`, the same without the Istio proxy, and the impostor, with the label and the ServiceAccount of `cartservice` ([three intruders](#three-intruders)). `-l app=intruder` picks the first two. The noisy neighbor of the resources block is there too ([`e3-neighbor.yaml`](../isolation/e3-neighbor.yaml)), with what it reserves and the limit that each scenario gives it.

The two NetworkPolicy files go together, in one `kubectl apply -n boutique -f kustomize/components/security/netpol-deny-all.yaml -f kustomize/components/security/netpol-shop.yaml`: with the deny-all alone, the shop stops at once, also on the connections already open. The watch, load and e2e pods bring their own NetworkPolicy, which lets them reach `frontend`, the DNS and, for their Istio proxy, `istiod`. `kubectl delete netpol --all -n boutique` removes them all, those three included.

The patches change the Deployment of the shop (`kubectl patch deployment productcatalogservice -n boutique --patch-file kind/lab/spread.yaml`); `kubectl replace -n boutique -f kubernetes-manifests/productcatalogservice.yaml` brings it back.

The labs of Task 4 were written for three workers without pools. With the pools, `boutique-worker2` is the node of k6, and a pod that names it, or that counts on three workers for the shop, lands elsewhere than in its note: the measurements of each note are those of the cluster of its day. To repeat one, give the lab pods the toleration and the `nodeSelector` of `app` and name `boutique-worker3` or `boutique-worker4`.

The stress pods run [stress-ng](https://github.com/ColinIanKing/stress-ng) from its author's image, which has no version tags, only one per commit: the one of release V0.22.02, pinned by digest.

The fake carts stay in Redis after the pod is gone. To remove them without restarting Redis: `kubectl exec -n boutique deploy/redis-cart -- redis-cli EVAL "for _, k in ipairs(redis.call('KEYS', 'cart:lab-*')) do redis.call('DEL', k) end" 0`.

The nodes share the CPU of the machine, so the noisy neighbor can take all of it, the desktop's included, and slows down the pods of the other nodes too. What protects the pods of its node are the weights of their cgroups: when CPU is short, the kernel shares it among the pods of a node in proportion to their CPU requests, and a pod that requests none gets what the others leave.

**Memory pressure in kind.** Each node reports the whole machine as its own (8 CPU and 13.6 GiB here, five times over), and kind sets no memory threshold for the kubelet to evict pods, only disk ones at 0 %. As the kubelet sees it, a node never runs low: the machine would run out first. To see an eviction, raise the threshold of one node of the shop for a while, to a bit less than it has free (`node.memory.availableBytes` in `kubectl get --raw /api/v1/nodes/boutique-worker3/proxy/stats/summary`), and put it back afterwards:

```sh
docker exec boutique-worker3 cp /var/lib/kubelet/config.yaml /var/lib/kubelet/config.yaml.orig
docker exec boutique-worker3 sed -i 's/^evictionHard:/evictionHard:\n  memory.available: 12400Mi/; s/^evictionPressureTransitionPeriod: 0s/evictionPressureTransitionPeriod: 30s/' /var/lib/kubelet/config.yaml
docker exec boutique-worker3 systemctl restart kubelet

docker exec boutique-worker3 mv /var/lib/kubelet/config.yaml.orig /var/lib/kubelet/config.yaml
docker exec boutique-worker3 systemctl restart kubelet
```

Restarting the kubelet doesn't stop the pods. Do it while the node has more free than the threshold: on start, the kubelet admits again the pods already running, and under memory pressure it rejects the BestEffort ones. The second change makes the node leave `MemoryPressure` 30 s after the pressure ends, instead of 5 min.

## The resilience factor by hand

What the resilience component will add to scenarios C and D (Task 8), as two files over the manifests: [`lab/resilience.yaml`](lab/resilience.yaml), a patch for any of the ten services (two replicas spread over the workers, and the 5 s `preStop` pause), and [`pdb-shop.yaml`](../kustomize/components/resilience/pdb-shop.yaml), a PDB for each. `redis-cart` stays at one replica.

```sh
for d in adservice cartservice checkoutservice currencyservice emailservice frontend paymentservice productcatalogservice recommendationservice shippingservice; do
  kubectl patch deployment $d -n boutique --patch-file kind/lab/resilience.yaml
done
kubectl apply -n boutique -f kustomize/components/resilience/pdb-shop.yaml

kubectl replace -n boutique -f kubernetes-manifests/      # back to git
kubectl delete -n boutique -f kustomize/components/resilience/pdb-shop.yaml
```

The ten rollouts run at once, and without the pause the old pods close too early (fault 3): the user sees a few 503 meanwhile. Each worker then holds one replica of most services, ~21 pods of the shop in all.

E2 kills a pod of the service under test while a user is watching ([`chaos/`](../chaos/README.md)). The two ways of Chaos Mesh, by hand (fault 3 of the [fault catalog](../docs/fault-catalog.md)):

```sh
kubectl delete pod <pod> -n boutique --grace-period=0 --force     # pod-kill: a new pod, after a SIGTERM
docker exec <node> kill -9 <pid>                                  # container-kill: a crash, the same pod restarts
```

The two recovery times are when the pod is ready again, the last transition of its `Ready` condition (to the second), and when the watch is served again, its next `200` line:

```sh
kubectl get pod <pod> -n boutique -o jsonpath='{.status.conditions[?(@.type=="Ready")].lastTransitionTime}'
```

A container that dies again within 10 min waits longer each time before the kubelet starts it again (10 s, then 20 s; the back-off of fault 1): a test that kills the same container again starts from a different state.

### Probes on a restart

A new pod gets traffic only once its readiness probe passes, so the probes add to the recovery of a service with one replica. The startup probes of the probe review (Task 9) are a patch per service, `lab/startup-<service>.yaml`, which takes the initial delays out of the other two probes: they wait for the startup probe instead, which checks every second. The checks a new pod failed are its `Unhealthy` events; the time of each one that passed is in the kubelet's probe metrics (fault 2 of the [fault catalog](../docs/fault-catalog.md)):

```sh
kubectl patch deployment cartservice -n boutique --patch-file kind/lab/startup-cartservice.yaml
kubectl get events -n boutique --field-selector involvedObject.name=<pod>,reason=Unhealthy
kubectl get --raw /api/v1/nodes/<node>/proxy/metrics/probes | grep 'pod="<pod>"' | grep -E 'prober_probe_(total|duration_seconds_(sum|count))'
```

The probe that needs more time to answer only takes a field (`timeoutSeconds`, 1 s by default; the manifests give 3 s to both probes of `cartservice` and `adservice`, fault 2):

```sh
kubectl patch deployment <service> -n boutique -p '{"spec":{"template":{"spec":{"containers":[{"name":"server","livenessProbe":{"timeoutSeconds":3}}]}}}}'
```

## The scheduler's scores

For each new pod, the scheduler first filters out the nodes where it can't go (a taint it doesn't tolerate, a label it requires, requests that don't fit), then scores the rest and binds the pod to the one with the highest score. The reasons of the filter are in the `FailedScheduling` events of a `Pending` pod; the scores, only in the scheduler's log at its highest verbosity. To see them, raise it for a while. The scheduler is a static pod of the control plane: its kubelet restarts it when its manifest changes, and would run as one more pod any file left in `/etc/kubernetes/manifests`, so the original is kept in `/root`:

```sh
docker exec boutique-control-plane sh -c 'cp /etc/kubernetes/manifests/kube-scheduler.yaml /root/kube-scheduler.yaml.orig &&
  sed "s|    - --leader-elect=true|&\n    - --v=10|" /root/kube-scheduler.yaml.orig > /root/kube-scheduler.yaml.v10 &&
  mv /root/kube-scheduler.yaml.v10 /etc/kubernetes/manifests/kube-scheduler.yaml'
kubectl logs -n kube-system kube-scheduler-boutique-control-plane |
  grep 'pod="boutique/productcatalogservice-' | grep -E 'scored|final score|bound'

docker exec boutique-control-plane mv /root/kube-scheduler.yaml.orig /etc/kubernetes/manifests/kube-scheduler.yaml
```

```text
"Plugin scored node for pod" pod="boutique/productcatalogservice-f4cb7dbfd-9755m" plugin="NodeResourcesFit" node="boutique-worker2" score=93
"Calculated node's final score for pod" pod="boutique/productcatalogservice-f4cb7dbfd-9755m" node="boutique-worker2" score=667
"Successfully bound pod to node" pod="boutique/productcatalogservice-f4cb7dbfd-9755m" node="boutique-worker2" evaluatedNodes=4 feasibleNodes=3
```

Each plugin scores each node from 0 to 100, times its weight: 3 for taints (only `PreferNoSchedule` ones the pod doesn't tolerate lower it), 2 for node affinity, pod affinity and topology spread, 1 for the others (the first lines of the log, `the scheduler starts to work with those plugins`, list them). With a single node left after the filter there are no scores. At this verbosity the log grows by about a megabyte every few minutes: put the manifest back once done.

## Node pools

kind has three node pools ([`cluster.yaml`](cluster.yaml)), each worker labeled with its pool, and tainted on the two pools of the experiment as it joins:

| Node | Pool | Taint | What runs there |
|---|---|---|---|
| `boutique-worker` | `sistema` | none | What tolerates neither of the others: Argo CD, Prometheus, Grafana, istiod, Kyverno, the controller of Chaos Mesh, the operator of Cilium, one replica of CoreDNS |
| `boutique-worker2` | `carga` | `pool=carga:NoSchedule` | k6: the watch, load and e2e pods, and the Jobs of [`k6/`](../k6/README.md) |
| `boutique-worker3`, `boutique-worker4` | `app` | `pool=app:NoSchedule` | The shop, by hand and in every scenario, and the agent of Chaos Mesh |

```sh
kubectl get nodes -L pool
kubectl get pods -A -o wide --field-selector spec.nodeName=boutique-worker3
```

A `NoSchedule` taint keeps new pods that don't tolerate it off the node, and leaves the ones already there; a `NoExecute` taint also evicts them, at once or after the `tolerationSeconds` of their toleration ([`lab/noexecute.yaml`](lab/noexecute.yaml)). A toleration only lets a pod in: to send it to a pool it takes a `nodeSelector` (or node affinity) as well ([`lab/pools.yaml`](lab/pools.yaml)). Each file of [`kubernetes-manifests/`](../kubernetes-manifests/README.md) and the base of the overlays carry both for `app`; the watch, load and e2e pods, for `carga`. With the toleration alone, 2 of the 11 pods of the shop went to `sistema`, and nothing said so (fault 32 of the [fault catalog](../docs/fault-catalog.md)).

The DaemonSets that must run on every node tolerate every `NoSchedule` taint: Cilium, `istio-cni` and node-exporter. A DaemonSet that doesn't counts as desired only the nodes it can run on, and reports itself complete (`kubectl get ds`: 1 desired, 1 ready, with five nodes).

In kind the pools separate where each pod goes, not the CPU: the five nodes are containers of the same machine and share its 8 CPU. The isolation of the measurement, machines of its own for the shop, only comes in AKS.

**AKS has two of them,** `app`, the same, and `carga`, a single machine without a taint where `sistema` goes too: the subscription gives 6 CPUs ([ADR 0017](../docs/adr/0017-three-machines-in-aks.md)). Nothing asks for `sistema`, and the toleration that k6 has for `carga` changes nothing where there is no taint, so the same files work in both.

## Drain a node

`kubectl drain` cordons a node, so that no new pod goes there (`SchedulingDisabled` in `kubectl get nodes`), and then evicts its pods through the API, which keeps the `PodDisruptionBudget`s: an eviction that would leave a service below its budget is refused, and `drain` tries again every 5 s. It takes every pod of the node, and by default refuses three kinds: DaemonSet pods, which belong to the node (`--ignore-daemonsets`); pods with an `emptyDir`, whose data goes with them (`--delete-emptydir-data`, for `redis-cart`); and pods with no controller, which no one would create again (`--force`, for the watch and load pods). `--dry-run=server` shows what it would do.

```sh
kubectl drain boutique-worker3 --ignore-daemonsets --timeout=60s
kubectl uncordon boutique-worker3
```

The node stays cordoned after the drain, also after one that failed, until `uncordon`; the pods already moved don't come back. With the pools, the pods of the shop can only move to the other node of `app`. In kind they move to another node of the same machine, so a drain frees no CPU.

## Freeze a node

`docker pause boutique-worker3` freezes every process of the node, its kubelet and its pods, while the kernel still answers on the network: a node that hangs. `docker unpause boutique-worker3` brings it back, and its kubelet then removes the pods that were evicted meanwhile. What happens in between is in the [fault catalog](../docs/fault-catalog.md).

## Freeze a pod

`docker pause` freezes a whole node. To freeze a single pod, its process stops and resumes with a signal from its node (the PID as in [a pod's connections](#a-pods-connections)), while the kernel still answers on its network, as in an app that hangs:

```sh
docker exec <node> kill -STOP <pid>
docker exec <node> kill -CONT <pid>
```

Unlike on a frozen node, the kubelet keeps checking the pod: after three failed readiness checks the pod is no longer ready, and the liveness probe restarts its container. A stopped process doesn't take SIGTERM, so the kubelet waits the whole grace period (30 s) before the SIGKILL. While the pod isn't ready, the agent of Cilium keeps it in the Service as `(maintenance)` (`cilium-dbg service list` on the node of the client): no new connection goes to it, and those it had keep going there. What it does to the user is in the [fault catalog](../docs/fault-catalog.md) (fault 15).

## A pod's connections

Most images of the shop have no shell, so the open connections of a pod are read from its node, entering only its network namespace with the PID of its container:

```sh
kubectl get pod <pod> -n boutique -o wide                         # its node and its container ID
docker exec <node> crictl inspect -o go-template --template '{{.info.pid}}' <container-id without containerd://>
docker exec <node> nsenter -t <pid> -n ss -tn state established
```

In `frontend`, the other end of each connection is the ClusterIP of a Service, one per service; in the pod that answers, the other end is the pod IP of its client (`kubectl get pods -n boutique -o wide` gives the pod of each IP).

With two replicas, those connections say which one works: `frontend` keeps a single connection per service, so a replica gets the calls of the clients connected to it, and none if no client is (fault 14 of the [fault catalog](../docs/fault-catalog.md)). Only the connections into the port of the service, in each replica:

```sh
docker exec <node> nsenter -t <pid> -n ss -Htn state established '( sport = :3550 )'
```

The CPU of each replica, from cAdvisor ([load the shop](#load-the-shop)), says the same in another way: a replica with no client uses only what its probes cost, ~1m. How Cilium resolves each Service, with the state of each backend, is in its agent on the node of the client (`cilium-dbg service list`). There are no rules of kube-proxy (`iptables-save | grep -c KUBE-SVC` gives 0 on any node).

## Take the DNS down

CoreDNS answers at the ClusterIP of the `kube-dns` Service, in `kube-system`, which every pod has as its `nameserver` (`kubectl exec -n boutique intruder -- cat /etc/resolv.conf`). With its two replicas at 0, every lookup fails at once, as when the node that holds both of them fails:

```sh
kubectl scale deployment/coredns -n kube-system --replicas=0
kubectl scale deployment/coredns -n kube-system --replicas=2
kubectl get pods -n kube-system -l k8s-app=kube-dns -o wide
```

What it does to the shop is in the [fault catalog](../docs/fault-catalog.md) (fault 12).

## What a NetworkPolicy drops

A NetworkPolicy drops what it doesn't allow without an answer, so the caller only sees a wait until its deadline. Without Hubble, the agent of Cilium on the node of the pod still shows each drop, with both ends and the port the pod sees:

```sh
kubectl exec -n kube-system <cilium pod of the node> -c cilium-agent -- cilium-dbg monitor --type drop
kubectl exec -n kube-system <cilium pod of the node> -c cilium-agent -- cilium-dbg metrics list | grep 'Policy denied'
kubectl describe netpol <name> -n boutique                 # the rules as Kubernetes reads them
```

```text
xx drop (Policy denied) ... identity 21203->63564: 10.244.2.60:36752 -> 10.244.3.215:8082 tcp ACK
```

`cilium-dbg monitor` stops with Ctrl+C (or `timeout 10` in front of `kubectl`). The metric `cilium_drop_count_total` counts the drops of the node by direction and reason, with no pod or namespace; Prometheus reads it from each agent ([Prometheus and Grafana](#prometheus-and-grafana)). `cilium-dbg endpoint list` shows, for each pod of the node, its labels and whether a policy closes its way in (`POLICY (ingress) ENFORCEMENT`) and out.

Cilium knows a pod by its labels. After `kubectl label pod`, the pod took ~30 s to get its new identity, and a policy that selects the new label only applied then: wait until `cilium-dbg endpoint list` shows the label before measuring. A new policy over labels already there applies at once.

## Refuse a replica's callers

A NetworkPolicy closes a pod in silence ([`lab/netpol-gray.yaml`](lab/netpol-gray.yaml)): its callers get no answer and wait. To make a replica refuse them instead, as a port where nothing listens does, while the kubelet's probes still pass, a rule of the firewall of the kernel in the network namespace of its pod answers each packet into its port with a reset, except those of its own node, which come from the address of `cilium_host` and are the probes:

```sh
host=$(docker exec <node> ip -4 -o addr show cilium_host | awk '{print $4}' | cut -d/ -f1)
docker exec <node> nsenter -t <pid> -n iptables -I INPUT -p tcp --dport 3550 ! -s $host -j REJECT --reject-with tcp-reset
docker exec <node> nsenter -t <pid> -n iptables -D INPUT -p tcp --dport 3550 ! -s $host -j REJECT --reject-with tcp-reset
```

It applies at once, to the open connections too, needs no label, and doesn't depend on other policies, so it works the same with the shop's NetworkPolicies in place. The rule lives in the network namespace of the pod and goes with it. What each kind of cut does to the user is in the [fault catalog](../docs/fault-catalog.md) (fault 15).

## RBAC and the token of a pod

The API server knows two kinds of callers. A person, like the admin of kind, is whoever the client certificate of the kubeconfig names: Kubernetes keeps no users, and trusts the name and groups in the certificate. A pod is its ServiceAccount, `system:serviceaccount:<namespace>:<name>`, and proves it with a token that the kubelet mounts in the pod by default, in `/var/run/secrets/kubernetes.io/serviceaccount`. RBAC then says what each one may do: a Role lists verbs on resources of one namespace (a ClusterRole, of the whole cluster), and a RoleBinding gives it to users, groups or ServiceAccounts. With no binding, a ServiceAccount may only ask who it is and what it may do.

```sh
kubectl auth whoami                                       # kubernetes-admin, group kubeadm:cluster-admins
kubectl auth can-i --list -n boutique --as=system:serviceaccount:boutique:productcatalogservice
```

`--as` asks as another identity, with the admin's right to impersonate. From inside a pod, the token is a bearer header for any HTTP client ([`lab/api-client.yaml`](lab/api-client.yaml), with the ServiceAccount of `productcatalogservice`):

```sh
kubectl apply -n boutique -f kind/lab/api-client.yaml
kubectl exec -n boutique api-client -- sh -c 'S=/var/run/secrets/kubernetes.io/serviceaccount
  curl -s --cacert $S/ca.crt -H "Authorization: Bearer $(cat $S/token)" https://kubernetes.default.svc/api/v1/namespaces/boutique/secrets'
```

An exec needs more than curl (the API upgrades the connection to a stream), so a one-off pod with kubectl and the same ServiceAccount does it. The image of kubectl has no shell; its entrypoint is `kubectl`:

```sh
kubectl run attacker -n boutique --rm -i --restart=Never --quiet \
  --image=registry.k8s.io/kubectl:v1.36.4@sha256:b8d523e7b8cdc5e3caa0f8891ee9f504abf137dec786e6e0ddd33e4f272c2f13 \
  --overrides='{"spec":{"serviceAccountName":"productcatalogservice"}}' \
  -- exec -n boutique <redis-cart pod> -- redis-cli --scan --pattern 'cart:*'
```

An exec goes from the API server to the kubelet of the node, not over the network of the pods, so the NetworkPolicies of `redis-cart` don't see it. What does stop it is the deny-all: it also closes the way from a pod to the API server, and the request waits until curl gives up. What a Role that is too wide gives away is in the [fault catalog](../docs/fault-catalog.md) (fault 16).

## Pod Security Admission

A part of the API server that checks each new pod against one of three levels, set by labels on its namespace: `privileged` (anything goes, the default of a namespace with no label), `baseline` (no host namespaces, no privileged containers, no added capabilities beyond a short list) and `restricted` (also non-root, no privilege escalation, every capability dropped, a seccomp profile and only some volume types). Each level can be set in three modes at once: `enforce` rejects the pod, `warn` returns a warning to the client, and `audit` writes an annotation in the audit log of the API server, which kind doesn't keep. Each mode takes a version: `v1.36` keeps the rules of that release, while `latest` would take the new rules of each upgrade, and could reject on the next release a pod that passes today.

```sh
kubectl label --dry-run=server --overwrite ns boutique pod-security.kubernetes.io/enforce=restricted pod-security.kubernetes.io/enforce-version=v1.36
kubectl label ns boutique pod-security.kubernetes.io/enforce=restricted pod-security.kubernetes.io/enforce-version=v1.36 \
  pod-security.kubernetes.io/warn=restricted pod-security.kubernetes.io/warn-version=v1.36 \
  pod-security.kubernetes.io/audit=restricted pod-security.kubernetes.io/audit-version=v1.36
kubectl label ns boutique pod-security.kubernetes.io/enforce- pod-security.kubernetes.io/enforce-version- \
  pod-security.kubernetes.io/warn- pod-security.kubernetes.io/warn-version- \
  pod-security.kubernetes.io/audit- pod-security.kubernetes.io/audit-version-
```

The dry run names the pods already running that the new level would reject, and changes nothing. For a manifest, `kubectl apply --dry-run=server` in a namespace with the `warn` label says what each one breaks (kubectl prints each warning once, however many objects repeat it). The manifests of the shop only lack the seccomp profile, which [`lab/security.yaml`](lab/security.yaml) adds; the watch, load and e2e pods and the lab pods meet `restricted` already.

The level only applies when a pod is created: the pods already running stay. A Deployment that breaks it is accepted, with a warning; the pods its ReplicaSet creates are rejected, and that shows only in the `FailedCreate` events of the ReplicaSet and in the `ReplicaFailure` condition of the Deployment (fault 17 of the [fault catalog](../docs/fault-catalog.md)). The API server counts each decision by mode and level:

```sh
kubectl get events -n boutique --field-selector reason=FailedCreate
kubectl get --raw /metrics | grep '^pod_security_evaluations_total' | grep 'decision="deny"'
```

## Kyverno

[Kyverno](https://kyverno.io) checks each request against policies written as CEL expressions, as a webhook: the API server sends it the object and waits for its answer before storing it. It only runs in the namespaces of the security factor (scenarios B and D), labeled `security=on` ([`kyverno-values.yaml`](kyverno-values.yaml)): the API server doesn't call it for the others.

| | Version | Why |
|---|---|---|
| Kyverno | 1.20.0 (Helm chart 3.10.0) | The release the docs give as tested on Kubernetes 1.36 (1.34 to 1.37); they give no range for older ones. From 1.20, the old `ClusterPolicy` objects are no longer enforced: the policies are `ValidatingPolicy` (`policies.kyverno.io/v1`) |

In a session Argo CD installs it with these values, after Istio, and its policies after it ([a session](../argocd/README.md#a-session)). By hand, for a lab, without a session:

```sh
helm repo add kyverno https://kyverno.github.io/kyverno/
helm install kyverno kyverno/kyverno --version 3.10.0 -n kyverno --create-namespace -f kind/kyverno-values.yaml --wait
kubectl label ns boutique security=on
kubectl apply -k kustomize/policies

kubectl delete -k kustomize/policies
kubectl label ns boutique security-
helm uninstall kyverno -n kyverno --wait && kubectl delete namespace kyverno
kubectl delete crd cleanuppolicies.kyverno.io clustercleanuppolicies.kyverno.io clusterpolicies.kyverno.io policies.kyverno.io policyexceptions.kyverno.io
```

The chart keeps the CRDs of the old policies on uninstall, hence the last line. Only two of its four controllers run: the admission controller, which answers the API server, and the reports controller, which writes the PolicyReports; nothing uses the other two. With the three policies and the shop, they took 121-130 MiB of memory (143 MiB idle with all four).

[`kustomize/policies`](../kustomize/policies/kyverno-policies.yaml) has three policies, for what Pod Security Admission doesn't check: CPU and memory requests and limits in every container, images by digest (the shop's own `boutique/*` images of kind excepted), and no ServiceAccount token. Each also covers the pod template of Deployments and Jobs (`autogen`), so a Deployment that breaks one is refused at `kubectl apply`, not when its ReplicaSet creates pods. `kubectl get validatingwebhookconfigurations kyverno-resource-validating-webhook-cfg -o yaml` shows the webhook Kyverno registers for them, with its namespace selector and failure policy.

**Audit and Deny.** `validationActions: [Deny]` refuses the request; `[Audit]` lets it in and only records the failure (`[Audit, Warn]` also returns a warning to the client). Either way, the reports controller checks the objects already there in the background and writes one PolicyReport per object, ~35-50 s after it changes, with a `PolicyViolation` event on it:

```sh
kubectl get policyreports -n boutique                      # PASS / FAIL per object
kubectl get policyreport <name> -n boutique -o jsonpath='{range .results[*]}{.policy} {.result} {.message}{"\n"}{end}'
kubectl get events -n boutique --field-selector reason=PolicyViolation
```

**When Kyverno is down.** With `failurePolicy: Fail` (the policies' choice), the API server refuses a pod it can't check; with `Ignore`, it lets it in unchecked. A Kyverno that crashes keeps its webhooks, and the calls fail at once (`connection refused`) or after their 10 s timeout. A Kyverno scaled to 0 deletes them on the way out, and from then on nothing is checked, whatever the failure policy. What each choice does to a pod-kill is in the [fault catalog](../docs/fault-catalog.md) (fault 18).

### The signature of the CD

A fourth policy, of another kind ([`verify-images.yaml`](../kustomize/policies/verify-images.yaml)), installed with the other three in a session: for each image of a pod, Kyverno goes to its registry for its signature and lets it in only if it was made by the CD of `main` ([the note](../docs/notas/cd.md#kyverno-asking-for-the-signature)). In B and D it refuses the images built here, so the scenarios run those of the registry. To try it apart, in a session and with [a pod](lab/signed-pod.yaml) that passes everything else, so that what decides is the signature:

```sh
kubectl create namespace lab-signed
kubectl label namespace lab-signed security=on istio-injection=enabled pod-security.kubernetes.io/enforce=restricted
# IMAGE: an image by its digest, from the table that the CD leaves in the summary of its run; this one, of the first that signed.
sed "s|IMAGE|ghcr.io/pgr866/boutique/frontend@sha256:7ea2014ff70cc999a1c675075aadc94cc693ac94fe217ddc9d0a75fc54a23c7d|" \
  kind/lab/signed-pod.yaml | kubectl create --dry-run=server -f -

kubectl delete namespace lab-signed
```

Its «no» names each image that isn't signed, and why: «no matching attestations» if there is no signature for that digest, «expected SAN … got …» if it is of somebody else. With the mesh in the namespace, the proxy of Istio is one more image of the pod, among the containers of start.

**To try it with the images of another project,** which signs from GitHub as the CD does: [podinfo](https://github.com/stefanprodan/podinfo), believing its workflow instead of ours. Not in a session, where Argo CD puts the policy back as git says within seconds: with Kyverno installed by hand ([above](#kyverno)).

```sh
sed 's|subject: https://github.com/pgr866/.*|subjectRegExp: ^https://github.com/stefanprodan/podinfo/.github/workflows/release.yml@refs/tags/|' \
  kustomize/policies/verify-images.yaml | kubectl apply -f -
```

**Its time,** as the others' ([the security factor by hand](#the-security-factor-by-hand)): the webhook of this policy is apart, `ivpol.validate.kyverno.svc-fail-finegrained-require-signature` in `apiserver_admission_webhook_admission_duration_seconds`, and Kyverno counts it in `kyverno_admission_review_duration_seconds`, together with the other three: two questions for each pod. To see a pod that Kyverno remembers nothing of, `kubectl rollout restart deploy/kyverno-admission-controller -n kyverno`.

## The security factor by hand

What the security component will add to scenarios B and D (Task 8), over the manifests, without the parts of the mesh (mTLS `STRICT` and `AuthorizationPolicy`, in [the mesh with the security factor](#the-mesh-with-the-security-factor)) and `verifyImages`: the labels of the namespace (Pod Security Admission at `restricted`, and `security=on` for Kyverno), the patch of [`lab/security.yaml`](lab/security.yaml) on the eleven Deployments (seccomp profile, no ServiceAccount token), the NetworkPolicies, the `LimitRange` and `ResourceQuota` of [`quota-shop.yaml`](../kustomize/components/security/quota-shop.yaml), and the Kyverno policies, which need Kyverno installed ([Kyverno](#kyverno)). The requests and limits are already in the manifests.

```sh
kubectl apply -k kustomize/policies
kubectl label ns boutique security=on pod-security.kubernetes.io/enforce=restricted pod-security.kubernetes.io/enforce-version=v1.36 \
  pod-security.kubernetes.io/warn=restricted pod-security.kubernetes.io/warn-version=v1.36 \
  pod-security.kubernetes.io/audit=restricted pod-security.kubernetes.io/audit-version=v1.36
kubectl apply -n boutique -f kustomize/components/security/quota-shop.yaml -f kustomize/components/security/netpol-deny-all.yaml -f kustomize/components/security/netpol-shop.yaml
for d in adservice cartservice checkoutservice currencyservice emailservice frontend paymentservice productcatalogservice recommendationservice shippingservice redis-cart; do
  kubectl patch deployment $d -n boutique --patch-file kind/lab/security.yaml
done
```

Back to git: first the labels (with `restricted` enforced, the pods of the original manifests would be refused), then the rest.

```sh
kubectl label ns boutique security- pod-security.kubernetes.io/enforce- pod-security.kubernetes.io/enforce-version- \
  pod-security.kubernetes.io/warn- pod-security.kubernetes.io/warn-version- \
  pod-security.kubernetes.io/audit- pod-security.kubernetes.io/audit-version-
kubectl replace -n boutique -f kubernetes-manifests/
kubectl delete -n boutique -f kustomize/components/security/quota-shop.yaml
kubectl delete netpol --all -n boutique
kubectl delete -k kustomize/policies
```

Each new pod then goes through three checks of the API server, in this order: the `LimitRange` fills in the requests and limits a container lacks, Pod Security Admission and the Kyverno policies check the pod (so a pod that sets no resources passes Kyverno's rule with the defaults), and the `ResourceQuota` charges it to the namespace. The intruder of E3 gets the defaults and is admitted, and only the NetworkPolicies keep it out of `redis-cart`. With the resilience factor on top ([the resilience factor](#the-resilience-factor-by-hand)), scenario D, the quota holds the 21 pods and still has room for one more per Deployment.

## Istio

[Istio](https://istio.io) in sidecar mode: each new pod of a namespace labeled `istio-injection=enabled` gets one more container, the proxy (Envoy), and all the traffic of the pod goes in and out through it. `istiod` is the control plane: it gives each proxy its config and its certificate. The proxy is added only when a pod is created, so labeling a namespace with the shop running takes a restart of every Deployment.

| | Version | Why |
|---|---|---|
| Istio | 1.32.0 (Helm charts `base`, `cni` and `istiod`) | Supported on Kubernetes 1.33 to 1.37, until ~June 2027, past the campaign. Installed with Helm, the same charts and values that will go to AKS, not the AKS add-on |

In a session Argo CD installs the three with these values, the CRDs first ([a session](../argocd/README.md#a-session)). By hand, for a lab, without a session:

```sh
helm repo add istio https://blob.istio.io/istio-release/charts
helm install istio-base istio/base --version 1.32.0 -n istio-system --create-namespace --wait
helm install istio-cni istio/cni --version 1.32.0 -n istio-system --wait
helm install istiod istio/istiod --version 1.32.0 -n istio-system -f kind/istiod-values.yaml --wait
kubectl label ns boutique istio-injection=enabled
for d in $(kubectl get deploy -n boutique -o name); do kubectl rollout restart $d -n boutique; done
```

The charts moved: the repo of older docs, `https://istio-release.storage.googleapis.com/charts`, stops at 1.30.8. [`istiod-values.yaml`](istiod-values.yaml) has the reasons of each value. Each pod of the shop then shows `2/2` in `kubectl get pods`, and its spec two init containers: `istio-validation`, which checks that the redirection is in place and exits, and `istio-proxy`, which keeps running (`restartPolicy: Always`): a native sidecar, which the kubelet starts before the app, holding the app until the proxy is ready, and stops after it. The kubelet's HTTP and gRPC probes are rewritten to the proxy's agent (`port: 15020`, `/app-health/<container>/...`), which checks the app from inside the pod.

**istio-cni.** The proxy needs the traffic of the pod redirected to it, a few iptables rules in the network namespace of the pod. Without `istio-cni`, an init container of each pod, `istio-init`, writes them, and for that it adds `NET_ADMIN` and `NET_RAW` and runs as root: Pod Security Admission at `restricted` rejects it. With it, a DaemonSet writes them as each pod is created, chained after Cilium in the CNI config of each node (`/etc/cni/net.d/05-cilium.conflist`, which `cni.exclusive: false` lets it edit), and the pod's own containers run as user 1337 with every capability dropped. To see the difference without installing twice, install `istiod` first with `--set pilot.cni.enabled=false` and dry-run a pod that meets `restricted` in a namespace with both labels:

```sh
kubectl create namespace lab
kubectl label ns lab istio-injection=enabled pod-security.kubernetes.io/enforce=restricted pod-security.kubernetes.io/enforce-version=v1.36
kubectl kustomize kind/watch | kubectl apply -n lab --dry-run=server -f -
```

```text
pods "watch" is forbidden: violates PodSecurity "restricted:v1.36": unrestricted capabilities (container "istio-init" must not include "NET_ADMIN", "NET_RAW" in securityContext.capabilities.add), runAsNonRoot != true (...), runAsUser=0 (...)
```

The same dry run passes once `istio-cni` is installed and `istiod` upgraded without the `--set`.

**Without the sidecars.** Without the label, the pods created from then on have no proxy, and `istiod` stays: that is how the shop goes from scenario A to its variant A0 (the shop without the mesh, for E1) and back, with a restart of every Deployment each way. The watch and load pods follow their namespace too: delete and apply them again after the change.

```sh
kubectl label ns boutique istio-injection-
for d in $(kubectl get deploy -n boutique -o name); do kubectl rollout restart $d -n boutique; done
```

**Uninstall,** once the sidecars are gone:

```sh
helm uninstall istiod istio-cni istio-base -n istio-system --wait && kubectl delete namespace istio-system
kubectl get crd -o name | grep 'istio.io' | xargs kubectl delete
kubectl delete configmap -A -l istio.io/config=true
```

Helm keeps the 15 CRDs of `base` on uninstall, hence the second line. The third: `istiod` writes the root certificate of the mesh into a ConfigMap of every namespace (`istio-ca-root-cert`, and `istio-ca-crl`), and nothing deletes them when it goes. On its way out, `istio-cni` takes its plugin out of the CNI config of each node and its binary out of `/opt/cni/bin`: the config of Cilium was left with the same content as before Istio (rewritten, with its keys in another order), and the pods created afterwards started and passed the e2e Job.

**The test pods.** The watch, load and e2e pods get a proxy too, as do the Jobs of [`k6/`](../k6/README.md) in the namespace `k6`, labeled for the mesh, and their own NetworkPolicies let them out to `istiod` (port 15012), where the proxy gets its certificate and config. Without that rule the proxy never gets ready, and, as a native sidecar, it holds the app: the e2e Job stayed `Init:1/2`, k6 never started, and the proxy logged `dial tcp <istiod>:15012: i/o timeout` (fault 13 of the [fault catalog](../docs/fault-catalog.md)). The CPU and memory of each proxy are those of its `istio-proxy` container in cAdvisor ([load the shop](#load-the-shop)).

### What the proxy sees and does

The proxy has to see the ClusterIP of a Service, not the IP of a pod that Cilium already chose: then it knows the service, and balances and cuts each request itself. With the IP of the pod it still knows the services that listen on the port of their Service, and not `frontend`, which doesn't: D then serves no page, with everything green ([tried on 2026-12-05](../docs/notas/azure-session.md#broken-on-purpose)). Cilium resolves Services at the socket only for host-network processes (`socketLB.hostNamespaceOnly`, [Cilium settings](#cilium-settings)), so inside a pod the app's connection still goes to the ClusterIP, and the proxy's go to the pods ([a pod's connections](#a-pods-connections), with `-p` for the process):

```sh
docker exec <node> nsenter -t <pid> -n ss -Htnp state established '( dport = :3550 )'
```

```text
10.244.1.170:34148  10.96.248.143:3550  users:(("frontend",...))    # the app, to the ClusterIP of the catalog; the proxy takes it
10.244.1.170:44252  10.244.2.38:3550    users:(("envoy",...))       # the proxy, to each replica
10.244.1.170:40996  10.244.1.171:3550   users:(("envoy",...))
```

With socket load balancing in the pod, the app would show a pod IP, and the proxy would pass its traffic through to that pod with no balancing and no circuit breaker, without any error. The proxy's admin API (`pilot-agent request`, in the `istio-proxy` container) shows its view of each service: `clusters` gives each endpoint with its requests, errors and health (`failed_outlier_check` when ejected), and `stats` the counters of each service, which [`istiod-values.yaml`](istiod-values.yaml) keeps (Istio drops most of them by default), and `config_dump` the whole config:

```sh
kubectl exec -n boutique <frontend pod> -c istio-proxy -- pilot-agent request GET clusters | grep 'outbound|3550||productcatalogservice' | grep -E 'rq_total|rq_error|health_flags'
kubectl exec -n boutique <frontend pod> -c istio-proxy -- pilot-agent request GET stats | grep 'outbound|3550||productcatalogservice'
```

Envoy balances each request, not each connection: with two replicas of `productcatalogservice`, the proxy of `frontend` sent 3464 and 3449 requests to each in a minute, where without the mesh one replica got all of them (fault 14 of the [fault catalog](../docs/fault-catalog.md)).

**No retries.** By default the proxy of the client retries a call twice on a failed connection, a refused stream or an `Unavailable` answer (to another replica if there is one), and the proxy of the server retries twice towards its own app if the app resets the connection before it takes the request. [`istiod-values.yaml`](istiod-values.yaml) turns both off for the whole mesh. It takes no restart: istiod pushes the new routes to every proxy. Each route of the config dump then has no `retry_policy`:

```sh
kubectl exec -n boutique <frontend pod> -c istio-proxy -- pilot-agent request GET config_dump | grep -c '"retry_policy"'   # 0
```

### The sidecar on start and stop

A new pod runs `istio-validation`, then the proxy, which asks `istiod` for its certificate and config, and only once the proxy is ready the app: the times are in its status.

```sh
kubectl get pod <pod> -n boutique -o jsonpath='{.metadata.creationTimestamp} {.status.initContainerStatuses[?(@.name=="istio-proxy")].state.running.startedAt} {.status.containerStatuses[?(@.name=="server")].state.running.startedAt} {.status.conditions[?(@.type=="Ready")].lastTransitionTime}'
```

For `productcatalogservice` it was 1-2 s from the pod to the proxy and 1-2 s more to the app, ready ~3 s after the pod was created, against ~1 s without the mesh. On a stop, the injector's `preStop` of the proxy starts draining it at once (`Agent draining proxy` in its log), the app keeps serving through its own `preStop` pause, and the kubelet stops the proxy only once the app has exited: 50 ms after it, in the logs of both containers (`kubectl logs -f <pod> -c istio-proxy --timestamps`, and `-c server`, from before the delete).

The kubelet's probes go to the proxy's agent, which checks the app from inside the pod. A frozen app still fails them: not ready after ~30 s, restarted by its liveness probe ([freeze a pod](#freeze-a-pod)). What changes is what `frontend` does meanwhile: its proxy chooses a replica for each request among the ready ones, so a pod that is no longer ready gets no more requests, also over the connections already open.

### A replica that refuses or drops, with the sidecar

The iptables rule of [refuse a replica's callers](#refuse-a-replicas-callers) doesn't work as it is in a pod with a sidecar: the pod's own iptables send what comes into port 3550 to the proxy (port 15006) before the rule sees it, and the probes come to the proxy's agent (port 15020), not to 3550. Matching the port the connection was opened to, and only what comes from outside the pod (`eth0`; the proxy reaches its app over `lo`):

```sh
docker exec <node> nsenter -t <pid> -n iptables -I INPUT -i eth0 -p tcp -m conntrack --ctorigdstport 3550 -j REJECT --reject-with tcp-reset   # refuses
docker exec <node> nsenter -t <pid> -n iptables -I INPUT -i eth0 -p tcp -m conntrack --ctorigdstport 3550 -j DROP                            # drops in silence
docker exec <node> nsenter -t <pid> -n iptables -D INPUT ...                                                                                  # the same rule, to remove it
```

The replica stays ready, its probes pass, and it applies at once, to the open connections too. In a run, the second is the partition of Chaos Mesh ([`chaos/e2b-gray.yaml`](../chaos/e2b-gray.yaml)), which matches the addresses of the callers instead of the port. What each one does to the user, with and without retries and circuit breaker, is in the [fault catalog](../docs/fault-catalog.md) (fault 15).

### The circuit breaker

Two files for `productcatalogservice`, the service of E2 and E2b, with two replicas ([the resilience factor](#the-resilience-factor-by-hand)):

- [`circuit-breaker.yaml`](../kustomize/components/resilience/circuit-breaker.yaml), part of the resilience factor (C and D): a `DestinationRule` that makes each client's proxy eject a replica after five failures in a row, for 30 s the first time (60 s the second, and so on), never more than half of them, and keep at most 100 requests open to the service. Without it is C′.
- [`timeout-catalog.yaml`](../kustomize/components/mesh/timeout-catalog.yaml), the same in the four scenarios: a `VirtualService` that gives each call to the catalog 1 s. With the 1 s to open a connection of [`istiod-values.yaml`](istiod-values.yaml), the proxy gives up on a replica that drops its packets before `frontend`'s deadline of 5 s, and counts it as a failure; if `frontend` gives up first, the proxy only sees the request cancelled.

```sh
kubectl apply -n boutique -f kustomize/components/mesh/timeout-catalog.yaml -f kustomize/components/resilience/circuit-breaker.yaml
kubectl delete -n boutique -f kustomize/components/mesh/timeout-catalog.yaml -f kustomize/components/resilience/circuit-breaker.yaml
```

The proxy of each client decides on its own: `frontend`'s and `recommendationservice`'s, which also calls the catalog, each eject the replica after their own failures. An ejection shows in the proxy of the client, while Kubernetes still has the replica ready and in the Service:

```sh
kubectl exec -n boutique <frontend pod> -c istio-proxy -- pilot-agent request GET clusters | grep 'outbound|3550||productcatalogservice' | grep health_flags
kubectl exec -n boutique <frontend pod> -c istio-proxy -- pilot-agent request GET stats | grep 'outbound|3550||productcatalogservice' | grep -E 'ejections_(active|enforced_total)|rq_timeout|connect_(fail|timeout)|pending_overflow'
```

```text
outbound|3550||productcatalogservice.boutique.svc.cluster.local::10.244.1.231:3550::health_flags::healthy
outbound|3550||productcatalogservice.boutique.svc.cluster.local::10.244.2.177:3550::health_flags::/failed_outlier_check
```

The counters are kept since the proxy started: two readings, before and after, give what a test did. The proxy applies a new `DestinationRule` or `VirtualService` a few seconds after `kubectl apply`, with no restart; `config_dump` shows it in the cluster (`outlier_detection`, `circuit_breakers`, `connect_timeout`) and the route (`timeout`) of the service.

## The mesh with the security factor

What the security component will add to scenarios B and D (Task 8) with the mesh: [the security factor by hand](#the-security-factor-by-hand), whose NetworkPolicies now also let every pod reach `istiod` ([`netpol-shop.yaml`](../kustomize/components/security/netpol-shop.yaml)) and whose quota counts a proxy in each pod ([`quota-shop.yaml`](../kustomize/components/security/quota-shop.yaml)), plus mTLS `STRICT` ([`mtls-strict.yaml`](../kustomize/components/security/mtls-strict.yaml)) and who may call each service by identity ([`authz-shop.yaml`](../kustomize/components/security/authz-shop.yaml)). With Istio and Kyverno installed ([Istio](#istio), [Kyverno](#kyverno)):

```sh
kubectl apply -k kustomize/policies
kubectl label ns boutique istio-injection=enabled security=on \
  pod-security.kubernetes.io/enforce=restricted pod-security.kubernetes.io/enforce-version=v1.36 \
  pod-security.kubernetes.io/warn=restricted pod-security.kubernetes.io/warn-version=v1.36 \
  pod-security.kubernetes.io/audit=restricted pod-security.kubernetes.io/audit-version=v1.36
kubectl apply -n boutique -f kustomize/components/security/quota-shop.yaml -f kustomize/components/security/netpol-deny-all.yaml -f kustomize/components/security/netpol-shop.yaml
for d in adservice cartservice checkoutservice currencyservice emailservice frontend paymentservice productcatalogservice recommendationservice shippingservice redis-cart; do
  kubectl patch deployment $d -n boutique --patch-file kind/lab/security.yaml
done
kubectl apply -n boutique -f kustomize/components/security/mtls-strict.yaml -f kustomize/components/security/authz-shop.yaml     # once every pod shows 2/2
```

The patch restarts every Deployment, and the new pods come with their proxy. Until then, a pod without one can't call a pod under `STRICT`, hence the last line. The watch, load and e2e pods follow their namespace: delete and apply them again after the label. Back to git, labels first, as in [the security factor by hand](#the-security-factor-by-hand):

```sh
kubectl label ns boutique istio-injection- security- pod-security.kubernetes.io/enforce- pod-security.kubernetes.io/enforce-version- \
  pod-security.kubernetes.io/warn- pod-security.kubernetes.io/warn-version- \
  pod-security.kubernetes.io/audit- pod-security.kubernetes.io/audit-version-
kubectl replace -n boutique -f kubernetes-manifests/
kubectl delete -n boutique -f kustomize/components/security/quota-shop.yaml -f kustomize/components/security/mtls-strict.yaml -f kustomize/components/security/authz-shop.yaml
kubectl delete netpol --all -n boutique
kubectl delete -k kustomize/policies
```

What the faults of this part did to the user is in the [fault catalog](../docs/fault-catalog.md) (21 to 24), and the measurements in the [note](../docs/notas/mesh-security.md).

### The proxy under the admission

The `LimitRange`, Pod Security Admission, Kyverno and the quota see each pod after Istio has added the proxy and its init container, `istio-validation`, which run the same image and get the same resources. [`istiod-values.yaml`](istiod-values.yaml) gives both an image by digest and limits within the `LimitRange` (1 CPU and 256 MiB), in the four scenarios. A bare pod goes through the whole admission, the injection included, and a dry run shows the first check that refuses it, as a 403:

```sh
kubectl apply -n boutique --dry-run=server -l app=intruder -f isolation/e3-intruder.yaml
kubectl apply -n lab --dry-run=server -l app=intruder -f isolation/e3-intruder.yaml -o yaml     # in a namespace with the label and nothing else: the pod as injected
```

A Deployment passes Kyverno even when its proxy wouldn't: the template has no proxy, only its pods (fault 21). `istiod` takes its values only as strings where Kubernetes takes quantities: `--set global.proxy.resources.limits.cpu=1` is refused, only in its log, and the previous values stay; use `--set-string`, or quotes in the file. The CPU limit of the proxy also sets its worker threads (1 with a limit of 1, 2 with the chart's 2):

```sh
kubectl logs -n istio-system deploy/istiod | grep 'update error'
kubectl exec -n boutique <pod> -c istio-proxy -- pilot-agent request GET server_info | grep '"concurrency"'
```

After a refusal, a ReplicaSet tries again less and less often, minutes apart. Touching it makes it try at once: `kubectl annotate rs <name> -n boutique retry=$(date +%s) --overwrite`.

**The proxy's token.** With `automountServiceAccountToken: false`, the proxy still gets its certificate: Istio mounts in its container, and only there, a token of the pod's ServiceAccount for `istiod` (audience `istio-ca`, 12 h), which the API server doesn't accept (fault 16):

```sh
T=$(kubectl exec -n boutique <pod> -c istio-proxy -- cat /var/run/secrets/tokens/istio-token)
curl -sk -o /dev/null -w '%{http_code}\n' -H "Authorization: Bearer $T" \
  "$(kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}')/api/v1/namespaces/boutique/secrets"   # 401
kubectl exec -n boutique <pod> -c istio-proxy -- pilot-agent request GET certs | grep -E 'uri|expiration_time'     # spiffe://cluster.local/ns/boutique/sa/<service>, 24 h
```

### mTLS

Between two pods with the proxy, the traffic is mutual TLS in every scenario: each proxy accepts both TLS and plain text on the ports of its app (`PERMISSIVE`, the default), and a client's proxy uses TLS when the other end has a proxy. [`mtls-strict.yaml`](../kustomize/components/security/mtls-strict.yaml), a `PeerAuthentication` named `default` in the namespace, takes the plain text away for that namespace only. The proxy that is called says how each request or connection came, in `istio_requests_total` (HTTP and gRPC) and `istio_tcp_connections_opened_total` (TCP), with `reporter="destination"`: `connection_security_policy` is `mutual_tls` or `none`, and `source_principal` the identity of the caller.

```sh
kubectl exec -n boutique <redis-cart pod> -c istio-proxy -- pilot-agent request GET stats/prometheus |
  grep '^istio_tcp_connections_opened_total' | grep 'reporter="destination"'
```

```text
istio_tcp_connections_opened_total{reporter="destination",source_workload="cartservice",source_principal="spiffe://cluster.local/ns/boutique/sa/cartservice",...,connection_security_policy="mutual_tls"} 2
istio_tcp_connections_opened_total{reporter="destination",source_workload="unknown",source_principal="unknown",...,connection_security_policy="none"} 1
```

That is the check here: neither the nodes of kind nor the agent of Cilium have a packet capture tool, and `cilium-dbg monitor` doesn't show the payload. A `DestinationRule` that sets `tls` replaces the proxy's choice for its service: with `mode: DISABLE`, `STRICT` refuses every call, and without `STRICT` they go in plain text (fault 23). None sets it.

### Who may call each service

[`authz-shop.yaml`](../kustomize/components/security/authz-shop.yaml) has a policy with no rules for the whole namespace, which lets nothing in, and an `ALLOW` policy per service with its callers, the graph of [`netpol-shop.yaml`](../kustomize/components/security/netpol-shop.yaml). The proxy of the pod that is called checks the identity in the certificate of the caller, its ServiceAccount, which `istiod` signs only for a pod that runs as it. `serviceAccounts: [frontend]` is the ServiceAccount `frontend` of the namespace of the policy: the proxy matches `spiffe://.+/ns/<namespace>/(.+/|)sa/frontend(/.+)?` (in `config_dump`), so the same file works in every namespace, where a full principal (`cluster.local/ns/boutique/sa/frontend`) would not (fault 24). `frontend` lets in any identity of the mesh, as its NetworkPolicy lets in anyone. Each proxy counts its decisions:

```sh
kubectl exec -n boutique <pod> -c istio-proxy -- pilot-agent request GET stats | grep -E 'rbac\.(allowed|denied)' | grep -v ': 0$'
```

A refused HTTP or gRPC call gets a 403, which `frontend` turns into a 403 for the user and logs as a warning (`PermissionDenied desc = RBAC: access denied`); a TCP connection, as to `redis-cart`, is closed as soon as it opens (`Error: Server closed the connection` in `redis-cli`).

### Three intruders

| Pod | What it is | What stops it from `redis-cart` |
|---|---|---|
| `intruder` | With the proxy, as any new pod of the namespace, and the ServiceAccount `default` | The NetworkPolicies, or the `AuthorizationPolicy` |
| `intruder-plain` | Without the proxy (label `sidecar.istio.io/inject: "false"`): no certificate, plain text | The NetworkPolicies, `STRICT`, or the `AuthorizationPolicy` |
| `impostor` | With the label and the ServiceAccount of `cartservice`, never ready | None |

```sh
kubectl apply -n boutique -f isolation/e3-intruder.yaml
kubectl exec -n boutique intruder -c tools -- timeout 5 redis-cli -h redis-cart PING
kubectl exec -n boutique intruder-plain -c tools -- timeout 5 redis-cli -h redis-cart PING
```

Each layer refuses in its own way, which tells which one acted:

| Layer | The intruder with the proxy | The intruder without it |
|---|---|---|
| NetworkPolicy | `Connection reset by peer` after 1 s: its own proxy gave up connecting (`connectTimeout`) | No answer, until `timeout` gives up |
| `STRICT` | Gets in: it has a certificate | `Connection reset by peer` at once |
| `AuthorizationPolicy` | `Server closed the connection` at once | The same: plain text has no identity |

The impostor gets in through all three: its label is the one the NetworkPolicy of `redis-cart` lets in, and `istiod` signs it a certificate of `cartservice`. The boundary is who may create a pod in the namespace with that ServiceAccount, which takes no other permission:

```sh
kubectl auth can-i create pods -n boutique --as=system:serviceaccount:boutique:cartservice      # no; and the pods have no token
kubectl auth can-i create deployments -n boutique --as=system:serviceaccount:istio-system:istiod  # yes: istiod deploys Gateways
```

### What it costs

**At run time** (H1), `STRICT` and the `AuthorizationPolicy` go in and out with `kubectl apply` and `kubectl delete` of their two files, with no restart: the same pods, on the same nodes, serve both conditions, and alternating them (A, B, A, B) leaves out the drift of the machine. Each round, the `latency` lines of the watch ([watch the shop](#watch-the-shop)) and the CPU and memory of every container from cAdvisor ([load the shop](#load-the-shop)), the proxies apart from the apps. Without the CPU limits of the apps, which Kyverno and the `LimitRange` would ask for: they would mix the throttling of `frontend` (fault 7) into the comparison. Take the `security=on` label and the `LimitRange` out first.

**At admission** (H4b), the API server's histograms, two readings around each pod-kill, as in the [security note](../docs/notas/security.md): the whole creation (`apiserver_request_duration_seconds`, `POST` to `pods`), and each webhook (`apiserver_admission_webhook_admission_duration_seconds`), which with the mesh adds the injection of the proxy, `namespace.sidecar-injector.istio.io`, in the four scenarios:

```sh
kubectl get --raw /metrics | grep -E '^apiserver_admission_webhook_admission_duration_seconds_(sum|count)' | grep 'operation="CREATE"' | grep 'rejected="false"'
```

In the campaign, and in AKS, where the API server is two copies with their own counters, the time of the admission comes from Kyverno and istiod themselves ([ADR 0022](../docs/adr/0022-the-time-of-the-admission.md)): the rules `kyverno:pod_admission_duration_seconds:mean_rate1m` and `istiod:sidecar_injection_duration_seconds:mean_rate1m` of [`observability/`](../observability/README.md).

## The base with Kustomize

[`kustomize/base`](../kustomize/README.md) generates the same shop as `kubernetes-manifests/`, object by object, without the requests and limits of its containers, which belong to the security factor ([the scenarios](#the-scenarios)). To run it next to the shop deployed by hand, in a namespace of its own:

```sh
kubectl create namespace boutique-base
kubectl apply -k kustomize/base -n boutique-base
kubectl diff -k kustomize/base -n boutique-base         # prints nothing: the namespace holds what the base generates
kubectl apply -k e2e -n boutique-base                   # then as in e2e/README.md; the watch and load pods too
kubectl delete namespace boutique-base
```

`kubectl diff -k kustomize/base -n boutique`, against the shop deployed from `kubernetes-manifests/`, prints nothing as well, but not because they are the same: `kubectl apply` only removes the fields it put there itself, and the shop by hand was last written by `kubectl replace`, so the requests and limits that the base no longer has would stay (fault 31 of the [fault catalog](../docs/fault-catalog.md)).

### What Kustomize doesn't say

Each kustomization of [`lab/kustomize/`](lab/kustomize) takes the base and gets one thing wrong, the way it happens by hand. With the base deployed in `boutique-base`:

```sh
kubectl kustomize kind/lab/kustomize/image-typo | grep 'image: boutique/frontend'    # still the tag of the base
kubectl diff -k kind/lab/kustomize/image-typo -n boutique-base                       # nothing
kubectl diff -k kind/lab/kustomize/patch-target-typo -n boutique-base                # nothing
kubectl diff -k kind/lab/kustomize/patch-container-typo -n boutique-base             # The Deployment "frontend" is invalid: spec.template.spec.containers[0].image: Required value
kubectl apply --dry-run=server -k kind/lab/kustomize/selector-label -n boutique-base  # each Deployment: spec.selector ... field is immutable; each Service: configured
```

An `images` entry or a patch `target` that matches nothing changes nothing, and neither `kubectl kustomize` nor the API server complains: the only sign is a `kubectl diff` with nothing where a change was expected. A patch with the name of a container misspelled adds a container, and the API server refuses it, at `kubectl diff` already. A label added to the selectors is refused for each Deployment, while each Service takes it, and `kubectl apply` goes on with the next object: without the dry run, the Services are left pointing at labels no pod has. What each one costs the user, with the watch pod and 20 page loads a second, is in the [fault catalog](../docs/fault-catalog.md) (faults 25 to 27). `kubectl apply -k kustomize/base -n boutique-base` puts the base back.

## The scenarios

The overlays of [`kustomize/overlays`](../kustomize/README.md) (A to D, and the variants A0 and C′), each in the namespace it creates, `boutique-<overlay>`. For a run, Argo CD deploys them, with what they need ([a session](../argocd/README.md#a-session)). What follows is the same by hand, for the labs. Every scenario but A0 needs Istio ([Istio](#istio)); B and D also need Kyverno with its policies ([Kyverno](#kyverno)): installed once, they act on the namespaces of the scenarios by their labels, which the overlays set. A new scenario goes in this order, since a server dry run stores nothing, not even the namespace ([`kustomize/README.md`](../kustomize/README.md#a-new-scenario)):

```sh
kubectl apply -k kustomize/overlays/b -l kubernetes.io/metadata.name   # the namespace alone, with its labels
kubectl apply -n boutique-b --dry-run=server -l app=intruder -f isolation/e3-intruder.yaml   # a bare pod through the injection and the whole admission
kubectl apply --dry-run=server -k kustomize/overlays/b
kubectl apply -k kustomize/overlays/b
kubectl wait --for=condition=available deploy --all -n boutique-b --timeout=300s
kubectl apply -k e2e -n boutique-b                                     # then as in e2e/README.md; the watch and load pods too

kubectl delete -k kustomize/overlays/b                                 # the namespace and everything in it, the test pods too
```

A bare pod in a new namespace of B or D, before its `LimitRange` exists, is refused by Kyverno (it sets no requests or limits) once the proxy is in and Pod Security has let it through; afterwards, it gets the defaults of the `LimitRange` and is admitted. Applying again while the namespace is being deleted is refused for every object (`being terminated`): `kubectl wait --for=delete namespace/boutique-b` first. A label set by hand on the namespace goes away with the next apply of its overlay.

Every scenario lands on the two nodes of `app`, from the base ([node pools](#node-pools)). With two scenarios under load, the shop by hand, Istio, Kyverno, Prometheus, Grafana, Chaos Mesh and Argo CD, the host had ~2 GiB available of its 13.6 GiB: the four at once don't fit, two at a time do. The campaign has only the one it measures ([ADR 0008](../docs/adr/0008-scenarios-deployed-on-request.md)).

### Validate a scenario

What the validation of Task 4 checked in each scenario, with Istio and Kyverno installed. Lateral movement, from a pod no rule allows, with and without the proxy, and from one that passes for `cartservice` ([three intruders](#three-intruders)): in B and D only the impostor reads the carts; in A and C, all three.

```sh
kubectl apply -n boutique-b -f isolation/e3-intruder.yaml
kubectl exec -n boutique-b intruder -c tools -- timeout 5 redis-cli -h redis-cart PING          # Connection reset by peer, after 1 s
kubectl exec -n boutique-b intruder-plain -c tools -- timeout 5 redis-cli -h redis-cart PING    # no answer, until timeout gives up
kubectl exec -n boutique-b impostor -c tools -- timeout 5 redis-cli -h redis-cart PING          # PONG
kubectl delete -n boutique-b -f isolation/e3-intruder.yaml
```

The `LimitRange` and the quota of B and D, with the two pods of [`lab/over-limits.yaml`](lab/over-limits.yaml), which meet Pod Security and Kyverno, in a server dry run:

```sh
kubectl apply -n boutique-b --dry-run=server -f kind/lab/over-limits.yaml
```

```text
pods "too-big" is forbidden: maximum cpu usage per Container is 1, but limit is 2
pods "over-quota" is forbidden: exceeded quota: shop, requested: requests.cpu=4020m, used: requests.cpu=1780m, limited: requests.cpu=5
```

A kill of the catalog, as E2 will do it, with the watch pod and the load running ([the resilience factor](#the-resilience-factor-by-hand)): `kubectl delete pod <pod> -n boutique-b --grace-period=0 --force`. The pages that failed meanwhile are the error lines of `frontend`; with a selector, `kubectl logs` keeps only the last 10 lines of each pod unless told otherwise:

```sh
kubectl logs -n boutique-b -l app=frontend -c server --since=1m --tail=-1 | grep -c '"severity":"error"'
```

### What the namespace doesn't reach

[`lab/kustomize/host-full-name`](lab/kustomize/host-full-name/kustomization.yaml) is scenario A with the deadline of the catalog written with the full name of the Service of `boutique`. Kustomize moves the rule to `boutique-a` and leaves the name; the proxy of `frontend` then has no deadline for the catalog of its scenario (`0s`) and 1 s for that of `boutique`. The timeout of each route, from the proxy's config:

```sh
kubectl apply -k kind/lab/kustomize/host-full-name
kubectl exec -n boutique-a <frontend pod> -c istio-proxy -- pilot-agent request GET config_dump |
  python3 -c 'import json,sys; [print(vh["name"], r.get("route",{}).get("timeout")) for c in json.load(sys.stdin)["configs"] if c["@type"].endswith("RoutesConfigDump") for rc in c.get("dynamic_route_configs",[]) for vh in rc["route_config"].get("virtual_hosts",[]) if "productcatalogservice" in vh["name"] for r in vh["routes"]]'
kubectl apply -k kustomize/overlays/a                                  # back to git
```

What it costs the user, with a replica that drops its packets ([a replica that refuses or drops](#a-replica-that-refuses-or-drops-with-the-sidecar)), is in the [fault catalog](../docs/fault-catalog.md) (fault 28).

### A service forgotten

[`lab/kustomize/resources-forgotten`](lab/kustomize/resources-forgotten/kustomization.yaml) is scenario B with `adservice` left out of the requests and limits of the security component. Kyverno refuses its Deployment at `kubectl diff -k` already: it checks the template, which the `LimitRange` doesn't fill. To see what the defaults of the `LimitRange` would give it, the label of Kyverno comes off the namespace for a moment, and only the objects of `adservice` are applied (the whole overlay would put the label back first):

```sh
kubectl diff -k kind/lab/kustomize/resources-forgotten                 # denied the request: Policy require-requests-limits failed
kubectl label ns boutique-b security-
kubectl apply -k kind/lab/kustomize/resources-forgotten -l app=adservice
kubectl label ns boutique-b security=on
kubectl apply -k kustomize/overlays/b                                  # back to git
```

### Two Redis

[`lab/kustomize/replicas-everywhere`](lab/kustomize/replicas-everywhere/kustomization.yaml) is scenario C with two replicas for every Deployment, `redis-cart` included. Nothing refuses it; it shows in the carts, and only when the two replicas of `cartservice` connect to different Redis. Created from scratch, as the campaign does each run:

```sh
kubectl delete -k kustomize/overlays/c && kubectl wait --for=delete namespace/boutique-c
kubectl apply -k kind/lab/kustomize/replicas-everywhere -l kubernetes.io/metadata.name
kubectl apply -k kind/lab/kustomize/replicas-everywhere
kubectl apply -k e2e -n boutique-c                                     # the checks of the cart fail, some of the time
for r in $(kubectl get pod -n boutique-c -l app=redis-cart -o name); do kubectl exec -n boutique-c $r -c redis -- redis-cli DBSIZE; done
kubectl rollout restart deploy/cartservice -n boutique-c               # each replica connects again, to either Redis
```

### A field that leaves git

`kubectl apply` keeps what it applied in an annotation of each object (`kubectl.kubernetes.io/last-applied-configuration`), and only removes a field that was in it and no longer is in the file. A field written by `replace`, `create`, `edit`, `set` or `patch` stays when git drops it, and `kubectl diff` doesn't show it: only a warning of `apply` (`missing the kubectl.kubernetes.io/last-applied-configuration annotation`) gives it away. Who wrote each field of an object:

```sh
kubectl get deploy frontend -n boutique -o jsonpath='{.metadata.managedFields[*].manager}'    # kubectl-replace kubectl-client-side-apply ...
```

So a scenario is only ever written by `kubectl apply -k` of its overlay, and brought back to git by deleting it and applying it again (fault 31).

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

[kube-prometheus-stack](https://github.com/prometheus-community/helm-charts/tree/main/charts/kube-prometheus-stack): Prometheus and its operator, kube-state-metrics, node-exporter and Grafana, in the namespace `monitoring`, on the `sistema` node (node-exporter, a DaemonSet, on every node). [`prometheus-values.yaml`](prometheus-values.yaml) has the reasons of each value; [`observability/`](../observability/README.md), what Prometheus reads beyond the chart, the queries of the experiment and the dashboards. Part of the cluster at rest ([use](#use)): it doesn't change the shop, and the next blocks need it.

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

**The proxies of B and D.** Their NetworkPolicies let Prometheus in on 15090 only (`allow-prometheus`), and the watch, load and e2e pods carry the same rule, as does the namespace `k6`: without it, every target of the namespace stays down and its queries come back empty, with no error (fault 33 of the [fault catalog](../docs/fault-catalog.md)).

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
