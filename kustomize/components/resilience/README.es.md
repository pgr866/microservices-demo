# El factor de resiliencia

*[English](README.md)*

Todo lo que distingue a C de A, y a D de B. Pone a prueba **H4**: con él, el usuario se recupera antes y le fallan menos compras.

| Archivo | Qué es |
|---|---|
| [`kustomization.yaml`](kustomization.yaml) | Junta los otros cuatro |
| [`stateless.yaml`](stateless.yaml) | Dos réplicas de los diez servicios que no guardan estado, repartidas por los nodos, y una pausa de 5 s antes de parar |
| [`startup.yaml`](startup.yaml) | Una startup probe: pregunta cada segundo si el servicio ya ha arrancado |
| [`pdb-shop.yaml`](pdb-shop.yaml) | Un PodDisruptionBudget para cada servicio |
| [`circuit-breaker.yaml`](circuit-breaker.yaml) | El circuit breaker del catálogo |

Las órdenes de abajo son para el escenario D (`python3 argocd/scenario.py up boutique-d`); en C son las mismas.

## Dos réplicas, repartidas

- **Dos réplicas de los diez servicios *stateless*** (no guardan datos). **Redis se queda en 1:** duplicarlo sin replicar los datos dividiría los carritos.
- **`topologySpreadConstraints`** las reparte entre los nodos, con como mucho `maxSkew: 1` pod más en un nodo que en el más vacío:
  - **`topologyKey: kubernetes.io/hostname`:** el reparto es por nodo, porque kind no tiene zonas.
  - **`matchLabelKeys`:** cuenta solo los pods de la misma versión. Si no, los nuevos se repartirían alrededor de los viejos y quedarían desequilibrados al irse estos.
  - **`nodeTaintsPolicy: Honor`:** no cuenta los nodos prohibidos por un taint, como el control plane. Si no, parecerían nodos vacíos y atascarían el despliegue.
- **Por qué no una anti-afinidad obligatoria** («nunca dos en el mismo nodo»): con tantas réplicas como nodos, no cabe el pod extra de un rollout, y se bloquea (fallo 10).

```sh
kubectl get pods -n boutique-d -l app=frontend -o wide      # una en cada nodo
```

## Parar sin cortar

Al borrar un pod pasan dos cosas en paralelo: sale de su Service, y el kubelet lo para. El orden es **`preStop`** (la pausa de 5 s, solo en C y D) → **SIGTERM** (se le pide que pare; los servicios terminan lo que tienen, en 10 s como mucho) → **SIGKILL** si se agota el **plazo de gracia** (30 s desde el principio, con la pausa dentro).

La pausa hace falta porque, sin ella, el pod deja de escuchar antes de que la red se entere de que ya no está, y se corta ~1 s (fallo 3).

## Arrancar antes: la startup probe

**Comprueba cada 1 s hasta que acierta una vez, y mientras tanto las otras dos probes esperan.** Tras 60 fallos seguidos, reinicia el contenedor. Sustituye al `initialDelaySeconds` de la base, que esperaba un tiempo fijo: `cartservice` está listo a los 6 s en vez de a los 31.

## Mantenimiento: el PDB

- **`cordon`** marca un nodo para que no entren pods nuevos. **`drain`** hace eso y además desaloja los que tiene, para vaciarlo antes de un mantenimiento.
- **PodDisruptionBudget (PDB):** garantiza un mínimo de pods listos por servicio (`minAvailable: 1`), así que `drain` los saca de uno en uno. **Solo cuenta en los desalojos voluntarios,** nunca en un borrado directo ni en el pod-kill de E2.
- **`unhealthyPodEvictionPolicy: AlwaysAllow`:** deja sacar los pods que ya están rotos, para no atascar el `drain`.
- **No hay PDB con 1 réplica** (Redis, A y B): nunca se podría cumplir, y el `drain` esperaría para siempre (fallo 9).

```sh
kubectl get pdb -n boutique-d                                                    # ALLOWED DISRUPTIONS: cuántos se pueden sacar ahora
kubectl drain boutique-worker4 --ignore-daemonsets --delete-emptydir-data        # lo vacía; los pods se crean en el otro nodo
kubectl uncordon boutique-worker4                                                # lo devuelve, siempre
```

Los pods no vuelven solos a su nodo. Para dejarlo como estaba, `scenario.py up` otra vez.

## El circuit breaker

**Para el fallo gris:** una réplica que falla ante quienes la llaman, pero contesta a las probes, así que Kubernetes la ve sana y no hace nada.

- **Expulsar** (`outlierDetection`): tras **5 errores seguidos**, el proxy de quien llama deja de usar esa réplica **30 s** la primera vez, y más cada vez que recae. **Nunca saca a más de la mitad:** con dos, siempre queda una.
- **Limitar** (`connectionPool`): con más de 100 peticiones a la vez hacia el catálogo, contesta 503 al instante en vez de acumularlas.
- **Solo en el catálogo,** que es donde se provocan los fallos (en producción, en todos los servicios).
- **Cada proxy tiene el suyo:** `frontend`, `checkoutservice` y `recommendationservice` cuentan sus errores por separado.
- **Sin `tls` en la regla:** con él, mTLS `STRICT` rechaza todas las llamadas, y sin `STRICT` viajarían sin cifrar (fallo 23).
- Funciona porque el proxy [se rinde antes que `frontend`](../../../values/README.es.md#lo-que-decidimos) y sin reintentos.

**Verlo actuar.** En un terminal, el proxy de un `frontend`:

```sh
kubectl port-forward -n boutique-d deploy/frontend 15000:15000
```

En otro, el fallo gris (~9 min, y el fallo entra a los 5):

```sh
FAULT=chaos/e2b-gray.yaml k6/run.sh boutique-d d-gris
```

Y en un tercero, durante el fallo:

```sh
curl -s localhost:15000/clusters | grep '3550||productcatalogservice' | grep health_flags      # una healthy, y la otra /failed_outlier_check
kubectl get pods -n boutique-d -l app=productcatalogservice                                    # las dos 2/2 Running: Kubernetes no ve nada
```

En Grafana, el panel *Replicas ejected by the circuit breaker* de [Scenario](../../../observability/README.es.md#grafana).

## Qué pasa con y sin el factor

| Fallo | Con 1 réplica (A, B) | Con el factor (C, D) |
|---|---|---|
| **Muere un pod** (E2) | El testigo falla 3-4 s, hasta que hay otro pod | No nota nada, aunque el pod nuevo tarde algo más en estar listo |
| **Fallo gris** (E2b) | 100 % de las compras fallan: solo hay una réplica, y es la mala | 8-16 %, hasta que el circuit breaker la expulsa |
| **Se cuelga un nodo** | Kubernetes crea sus pods en otro a los ~6 min (1 en darlo por perdido y 5 de espera) | La otra réplica sigue sirviendo |

Los números de los dos primeros son del [piloto en kind](../../../campaign/README.es.md#lo-que-dio-el-piloto). Cómo se probó cada cosa, en la [nota](../../../docs/notes/resilience.md).
