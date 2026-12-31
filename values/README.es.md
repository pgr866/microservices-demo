# Los ajustes de las herramientas

*[English](README.md)*

Cómo se instala cada herramienta, igual en kind y en AKS. Cada una viene de un **chart** de Helm de sus autores (una plantilla de YAML con valores), y aquí está solo lo que le cambiamos. Qué versión, en [`argocd/tools/`](../argocd/tools/README.es.md).

| Archivo | Qué es | Se explica en |
|---|---|---|
| [`kind/cilium-values.yaml`](kind/cilium-values.yaml) | Cilium, la red | [Aquí](#cilium-la-red) |
| [`istiod-values.yaml`](istiod-values.yaml) | Istio: sin reintentos, 1 s para abrir una conexión, y la imagen y los recursos del proxy | [Aquí](#istio-el-mesh) |
| [`istio-cni-values.yaml`](istio-cni-values.yaml) | El agente de Istio en cada nodo: cuánto reserva | [Aquí](#istio-el-mesh) |
| [`kyverno-values.yaml`](kyverno-values.yaml) | Kyverno: solo para B y D | [`kustomize/policies/`](../kustomize/policies/README.es.md) |
| [`argocd-values.yaml`](argocd-values.yaml) | Argo CD: su página web es solo para mirar, y nunca toca los fallos | [`argocd/`](../argocd/README.es.md) |
| [`prometheus-values.yaml`](prometheus-values.yaml) | Prometheus y Grafana: solo las métricas que algo lee | [`observability/`](../observability/README.es.md) |
| [`chaos-mesh-values.yaml`](chaos-mesh-values.yaml) | Chaos Mesh: solo en los escenarios que se lo permiten | [`chaos/`](../chaos/README.es.md) |
| [`cert-manager-values.yaml`](cert-manager-values.yaml) | cert-manager: el certificado de la entrada pública | [`entrance/`](../entrance/README.es.md) |
| [`kind/metrics-server-values.yaml`](kind/metrics-server-values.yaml) | metrics-server: cuánta CPU usa cada pod, para el autoescalador | [`argocd/`](../argocd/README.es.md#el-autoescalador) |

- **[`aks/`](aks)** tiene lo que cambia en AKS, por encima del mismo archivo de aquí: tres copias de Kyverno, y más memoria para Prometheus.
- **[`kind/`](kind)** tiene lo que solo instala kind, porque AKS trae lo suyo: Cilium y metrics-server.
- **Lo que reserva cada herramienta está medido,** y es menos de lo que pide su chart: con lo del chart no cabrían en [la única máquina que les queda en AKS](../terraform/README.es.md#lo-que-azure-no-deja-y-lo-que-decidió).

## Cilium, la red

### Cómo funciona

- **CNI** (*Container Network Interface*): el estándar al que Kubernetes delega la red del clúster: dar IP a los pods, conectar los nodos y aplicar las NetworkPolicy.
- **Cilium:** un CNI basado en eBPF (código que se ejecuta en el kernel). Enruta, aplica las NetworkPolicy y sustituye a kube-proxy, la pieza de Kubernetes que reparte el tráfico de los Services.
- **Service (`ClusterIP`):** una IP y un nombre fijos delante de los pods que tienen una etiqueta, para no depender de las IP de cada pod, que cambian.
- **EndpointSlice:** la lista de las IP de los pods de ese Service que están listos. La consultan Cilium y el proxy de Istio para saber a quién pueden enviar tráfico.
- **CoreDNS:** el DNS del clúster. Resuelve nombres cortos dentro del mismo namespace (`cartservice`) o completos (`cartservice.boutique-a.svc.cluster.local`). Si cae, las conexiones abiertas siguen y fallan las nuevas.

### Lo que le cambiamos

Todo es para igualar a AKS, que también usa Cilium pero lo configura Microsoft:

- **`kubeProxyReplacement: true`:** Cilium asume todo el balanceo de los Services. [`kind/cluster.yaml`](../kind/cluster.yaml) no instala ni kube-proxy ni la red de serie de kind.
- **`routingMode: native`:** los pods de nodos distintos se hablan por rutas directas, sin túneles, y con los rangos de AKS (`10.244.0.0/16` para los pods, `10.96.0.0/16` para los Services).
- **`hubble.enabled: false`:** sin el visor de tráfico de Cilium, porque en AKS es de pago.
- **`prometheus.enabled: true`:** cuenta los paquetes que tira una NetworkPolicy. Es lo que firma quién paró al intruso.
- **`socketLB.hostNamespaceOnly: true`** y **`cni.exclusive: false`:** lo que necesita Istio. Con el primero, cada llamada llega al proxy con la IP del Service, y así sabe a dónde va; sin él, las llamadas se saltan el proxy y en D las rechaza mTLS `STRICT`. El segundo deja que `istio-cni` añada su parte a la red de los pods.

### Mirarlo

```sh
cilium status                                                       # si la red funciona en todos los nodos
kubectl get svc,endpointslices -n boutique-d                        # cada Service, y las IP de los pods que hay detrás
kubectl exec -n kube-system ds/cilium -c cilium-agent -- cilium-dbg service list    # lo mismo, como lo ve Cilium
```

## Istio, el mesh

### Cómo funciona

- **Service mesh:** una capa que se ocupa de las llamadas entre servicios (repartirlas, cifrarlas, cortarlas, medirlas) sin tocar su código.
- **Sidecar (Envoy):** un proxy en cada pod, el contenedor `istio-proxy`, que intercepta todo su tráfico. Es un sidecar **nativo**, un `initContainer` con `restartPolicy: Always`: arranca antes que la app y se detiene después.
- **istiod:** el plano de control. Inyecta el proxy en los pods nuevos y reparte la configuración y los certificados. Se activa con la etiqueta `istio-injection: enabled` en el namespace, y **solo afecta a los pods que se creen después**.
- **istio-cni:** un agente en cada nodo que manda el tráfico de cada pod a su proxy. Sin él lo haría un contenedor de arranque como root, que B y D rechazan (Pod Security `restricted`).
- **VirtualService** dice qué hacer con una petición (a dónde va, plazos, reintentos). **DestinationRule** dice cómo hablar con el destino (circuit breaker, conexiones). Son **CRD**: tipos de objeto nuevos que Istio añade a la API de Kubernetes.

### El problema que resuelve con gRPC

Cilium elige a qué réplica va una conexión solo cuando se abre, y gRPC mantiene una sola conexión abierta. **Sin mesh, `frontend` manda todo el tráfico a 1 de las 2 réplicas.** Matar una al azar daría resultados distintos según cuál muriera. Con el mesh, Envoy reparte **cada petición**, mitad y mitad, y da igual cuál muera.

### Lo que decidimos

- **El mesh está en los 4 escenarios, configurado igual.** Así su coste se paga igual en todos y no se mezcla con ningún factor. Si solo estuviera en C y D, no sabrías si la diferencia viene de la resiliencia o del mesh. A0, que es A sin mesh, mide cuánto cuesta.
- **Reintentos a 0.** Los 2 que hace por defecto esconderían el fallo y distorsionarían la latencia medida.
- **Quien corta primero cuenta el fallo.** `frontend` corta cada página a los 5 s. Si el proxy esperara lo mismo, `frontend` cancelaría antes, el proxy lo apuntaría como una cancelación del cliente y el circuit breaker nunca saltaría. Por eso el proxy se rinde antes: **1 s para abrir una conexión** (`connectTimeout`, aquí) y **1 s por llamada al catálogo** ([`timeout-catalog.yaml`](../kustomize/components/mesh/timeout-catalog.yaml)).
- **Los recursos del proxy, iguales en los 4:** reserva 20m y 64 MiB, con un límite de 1 CPU y 256 MiB.
- **Una sola copia de istiod, sin autoescalado,** para que nada cambie durante una medida.
- **Coste:** a 20 páginas/s en kind, el mesh sube la mediana de una página de ~11 a ~30 ms, y la CPU de la tienda un ~70 %.
- **Cuello de botella:** con su límite de 1 CPU, el proxy usa un solo hilo. En kind el de `frontend` se llena a ~120 páginas/s, sin que se note en el throttling. En AKS la tienda se satura antes, a 80, y por otro motivo: se llena la máquina de `frontend`, que solo tiene 2 CPU. Está igual en los 4, así que no favorece a ninguno, pero marca [la tasa de la campaña](../k6/README.es.md#la-calibración).

### Mirarlo

No hay una página del mesh entero, pero **cada proxy tiene la suya**. La de un pod de `frontend`, en <http://localhost:15000>:

```sh
kubectl port-forward -n boutique-d deploy/frontend 15000:15000
```

- `/clusters`: cada servicio al que llama, con las IP de sus réplicas, las peticiones que lleva y si alguna está expulsada.
- `/certs`: su certificado, con su identidad (`spiffe://cluster.local/ns/boutique-d/sa/frontend`) y cuándo caduca (24 h).

En otro terminal, solo lo del catálogo:

```sh
curl -s localhost:15000/clusters | grep '3550||productcatalogservice' | grep -E 'rq_total|health_flags'
```

`rq_total` sale casi igual en las dos réplicas: es el reparto por petición. `health_flags` dice `healthy`, o `/failed_outlier_check` si [el circuit breaker](../kustomize/components/resilience/README.es.md#el-circuit-breaker) la ha sacado.

```sh
kubectl get ns -L istio-injection                                             # qué namespaces están en el mesh
kubectl get virtualservice,destinationrule,peerauthentication,authorizationpolicy -n boutique-d
kubectl logs -n boutique-d deploy/frontend -c istio-proxy                     # el log del proxy
```
