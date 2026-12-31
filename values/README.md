# The settings of the tools

*[Español](README.es.md)*

How each tool is installed, in kind and in AKS alike. Each one comes from a Helm **chart** of its authors (a YAML template with values), and here is only what we change in it. Which version, in [`argocd/tools/`](../argocd/tools/README.md).

| File | What it is | Explained in |
|---|---|---|
| [`kind/cilium-values.yaml`](kind/cilium-values.yaml) | Cilium, the network | [Here](#cilium-the-network) |
| [`istiod-values.yaml`](istiod-values.yaml) | Istio: no retries, 1 s to open a connection, and the image and the resources of the proxy | [Here](#istio-the-mesh) |
| [`istio-cni-values.yaml`](istio-cni-values.yaml) | The agent of Istio on each node: how much it reserves | [Here](#istio-the-mesh) |
| [`kyverno-values.yaml`](kyverno-values.yaml) | Kyverno: only for B and D | [`kustomize/policies/`](../kustomize/policies/README.md) |
| [`argocd-values.yaml`](argocd-values.yaml) | Argo CD: its web page is only to look, and it never touches the faults | [`argocd/`](../argocd/README.md) |
| [`prometheus-values.yaml`](prometheus-values.yaml) | Prometheus and Grafana: only the metrics that something reads | [`observability/`](../observability/README.md) |
| [`chaos-mesh-values.yaml`](chaos-mesh-values.yaml) | Chaos Mesh: only in the scenarios that let it | [`chaos/`](../chaos/README.md) |
| [`cert-manager-values.yaml`](cert-manager-values.yaml) | cert-manager: the certificate of the public entrance | [`entrance/`](../entrance/README.md) |
| [`kind/metrics-server-values.yaml`](kind/metrics-server-values.yaml) | metrics-server: how much CPU each pod uses, for the autoscaler | [`argocd/`](../argocd/README.md#the-autoscaler) |

- **[`aks/`](aks)** has what changes in AKS, over the same file of here: three copies of Kyverno, and more memory for Prometheus.
- **[`kind/`](kind)** has what only kind installs, because AKS brings its own: Cilium and metrics-server.
- **What each tool reserves is measured,** and is less than what its chart asks for: with that of the chart they wouldn't fit on [the only machine that is left for them in AKS](../terraform/README.md#what-azure-doesnt-allow-and-what-it-decided).

## Cilium, the network

### How it works

- **CNI** (*Container Network Interface*): the standard to which Kubernetes delegates the network of the cluster: giving IPs to the pods, connecting the nodes and applying the NetworkPolicies.
- **Cilium:** a CNI based on eBPF (code that runs in the kernel). It routes, applies the NetworkPolicies and replaces kube-proxy, the piece of Kubernetes that shares out the traffic of the Services.
- **Service (`ClusterIP`):** a fixed IP and name in front of the pods that have a label, so as not to depend on the IPs of each pod, which change.
- **EndpointSlice:** the list of the IPs of the pods of that Service that are ready. Cilium and the proxy of Istio look at it to know whom they can send traffic to.
- **CoreDNS:** the DNS of the cluster. It resolves short names inside the same namespace (`cartservice`) or full ones (`cartservice.boutique-a.svc.cluster.local`). If it goes down, the open connections go on and the new ones fail.

### What we change in it

All of it is to match AKS, which also uses Cilium but with the settings of Microsoft:

- **`kubeProxyReplacement: true`:** Cilium takes on all the balancing of the Services. [`kind/cluster.yaml`](../kind/cluster.yaml) installs neither kube-proxy nor the default network of kind.
- **`routingMode: native`:** the pods of different nodes talk over direct routes, without tunnels, and with the ranges of AKS (`10.244.0.0/16` for the pods, `10.96.0.0/16` for the Services).
- **`hubble.enabled: false`:** without the traffic viewer of Cilium, because in AKS it is paid for.
- **`prometheus.enabled: true`:** counts the packets that a NetworkPolicy drops. It is what signs who stopped the intruder.
- **`socketLB.hostNamespaceOnly: true`** and **`cni.exclusive: false`:** what Istio needs. With the first one, each call reaches the proxy with the IP of the Service, and that is how it knows where it goes; without it, the calls skip the proxy and in D mTLS `STRICT` refuses them. The second one lets `istio-cni` add its part to the network of the pods.

### Look at it

```sh
cilium status                                                       # whether the network works on every node
kubectl get svc,endpointslices -n boutique-d                        # each Service, and the IPs of the pods behind it
kubectl exec -n kube-system ds/cilium -c cilium-agent -- cilium-dbg service list    # the same, as Cilium sees it
```

## Istio, the mesh

### How it works

- **Service mesh:** a layer that takes care of the calls between services (sharing them out, encrypting them, cutting them, measuring them) without touching their code.
- **Sidecar (Envoy):** a proxy in each pod, the container `istio-proxy`, which intercepts all its traffic. It is a **native** sidecar, an `initContainer` with `restartPolicy: Always`: it starts before the app and stops after it.
- **istiod:** the control plane. It injects the proxy into the new pods and hands out the configuration and the certificates. It is turned on with the label `istio-injection: enabled` on the namespace, and **only affects the pods created afterwards**.
- **istio-cni:** an agent on each node that sends the traffic of each pod to its proxy. Without it an init container would do it as root, which B and D refuse (Pod Security `restricted`).
- **VirtualService** says what to do with a request (where it goes, deadlines, retries). **DestinationRule** says how to talk to the destination (circuit breaker, connections). They are **CRDs**: new kinds of object that Istio adds to the API of Kubernetes.

### The problem that it solves with gRPC

Cilium chooses which replica a connection goes to only when it is opened, and gRPC keeps a single connection open. **Without the mesh, `frontend` sends all the traffic to 1 of the 2 replicas.** Killing one at random would give different results depending on which one died. With the mesh, Envoy shares out **each request**, half and half, and it doesn't matter which one dies.

### What we decided

- **The mesh is in the 4 scenarios, with the same settings.** That way its cost is paid the same in all of them and isn't mixed with any factor. If it were only in C and D, you wouldn't know whether the difference comes from the resilience or from the mesh. A0, which is A without the mesh, measures what it costs.
- **0 retries.** The 2 that it does by default would hide the fault and distort the latency measured.
- **Whoever cuts first counts the failure.** `frontend` cuts each page at 5 s. If the proxy waited just as long, `frontend` would cancel first, the proxy would write it down as a cancellation by the client and the circuit breaker would never trip. That is why the proxy gives up before: **1 s to open a connection** (`connectTimeout`, here) and **1 s per call to the catalog** ([`timeout-catalog.yaml`](../kustomize/components/mesh/timeout-catalog.yaml)).
- **The resources of the proxy, the same in the 4:** it reserves 20m and 64 MiB, with a limit of 1 CPU and 256 MiB.
- **A single copy of istiod, without autoscaling,** so that nothing changes during a measurement.
- **Cost:** at 20 pages/s in kind, the mesh takes the median of a page from ~11 to ~30 ms, and the CPU of the shop up by ~70 %.
- **Bottleneck:** with its limit of 1 CPU, the proxy uses a single thread. In kind that of `frontend` fills up at ~120 pages/s, without showing in the throttling. In AKS the shop saturates sooner, at 80, and for another reason: the machine of `frontend`, which only has 2 CPUs, fills up. It is the same in the 4, so it favors none, but it sets [the rate of the campaign](../k6/README.md#the-calibration).

### Look at it

There is no page of the whole mesh, but **each proxy has its own**. That of a pod of `frontend`, at <http://localhost:15000>:

```sh
kubectl port-forward -n boutique-d deploy/frontend 15000:15000
```

- `/clusters`: each service that it calls, with the IPs of its replicas, the requests it has had and whether any is ejected.
- `/certs`: its certificate, with its identity (`spiffe://cluster.local/ns/boutique-d/sa/frontend`) and when it expires (24 h).

In another terminal, only what is about the catalog:

```sh
curl -s localhost:15000/clusters | grep '3550||productcatalogservice' | grep -E 'rq_total|health_flags'
```

`rq_total` is almost the same in the two replicas: it is the sharing by request. `health_flags` says `healthy`, or `/failed_outlier_check` if [the circuit breaker](../kustomize/components/resilience/README.md#the-circuit-breaker) has taken it out.

```sh
kubectl get ns -L istio-injection                                             # which namespaces are in the mesh
kubectl get virtualservice,destinationrule,peerauthentication,authorizationpolicy -n boutique-d
kubectl logs -n boutique-d deploy/frontend -c istio-proxy                     # the log of the proxy
```
