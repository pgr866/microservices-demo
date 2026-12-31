# Los fallos del experimento (Chaos Mesh)

*[English](README.md)*

[Chaos Mesh](https://chaos-mesh.org) provoca los fallos de la campaña mientras corre la carga. El intruso y el vecino ruidoso no están aquí, porque son pods: [`isolation/`](../isolation/README.es.md).

| Archivo | Qué es |
|---|---|
| [`e2-pod-kill.yaml`](e2-pod-kill.yaml) | **E2:** mata un pod del catálogo |
| [`e2b-gray.yaml`](e2b-gray.yaml) | **E2b, un fallo gris:** durante 90 s, un pod del catálogo no contesta a quienes lo llaman, y Kubernetes lo ve tan sano como siempre |
| [`inject.py`](inject.py) | Provoca uno de los dos en su momento, apunta cuándo fue y si ocurrió, y lo borra |

## Cómo funciona

- **Cada fallo es un objeto de la API** (un experimento): **PodChaos** mata pods y **NetworkChaos** corta la red. El fallo empieza al crear el objeto y termina al cumplirse su duración o al borrarlo.
- **Controlador:** un pod que vigila los experimentos. Cuando aparece uno, elige los pods y lanza el fallo. Un pod-kill lo hace él mismo; un corte de red se lo encarga al agente del nodo.
- **Agente:** un pod en cada nodo de la tienda, que corre como root. Entra en la red del pod elegido, pone una regla en el firewall del kernel que tira sus paquetes, y la quita al acabar.

### E2, el pod-kill

- **`mode: one`:** uno al azar. En A y B es el único que hay; en C y D, uno de dos.
- **`gracePeriod: 0`:** el pod sale de la API al momento, y el kubelet le da solo 2 s para parar, en vez de 30.
- **Por qué matar el pod y no su contenedor:** un contenedor muerto se reinicia dentro del mismo pod, sin pasar por la admisión, y H4b mide justo lo que la admisión añade a un pod nuevo.
- **Por qué el catálogo:** está en casi todas las páginas, no guarda datos y arranca en ~1 s, así que se mide Kubernetes y no lo que tarda el servicio.

### E2b, el fallo gris

- **Una partición de red** entre una réplica del catálogo y quienes la llaman (`frontend`, `checkoutservice` y `recommendationservice`). Los paquetes se tiran en silencio: nadie recibe un «no», todos esperan. Por eso hacen falta [los plazos de 1 s del proxy](../values/README.es.md#lo-que-decidimos).
- **El `target` lo hace gris.** Sin él, el corte alcanzaría también a las probes, Kubernetes la reiniciaría y ya no sería un fallo gris (fallo 41).
- **La duración va en el objeto:** si el script muere, el fallo acaba igual.

## Provocarlos

Con el escenario en marcha ([`argocd/`](../argocd/README.es.md#un-escenario)), desde la raíz del repositorio:

```sh
FAULT=chaos/e2-pod-kill.yaml k6/run.sh boutique-a a-1     # la carga, el testigo y el fallo en el minuto 2 de la medida
FAULT=chaos/e2b-gray.yaml k6/run.sh boutique-c c-1
```

Deja en `results/<ejecución>/` lo que pasó (`fault.json`) y lo que costó (`mttr.json`, de [`k6/mttr.py`](../k6/mttr.py)).

**Verlo mientras pasa,** en otro terminal:

```sh
kubectl get podchaos,networkchaos -A                                          # el fallo activo, si lo hay
kubectl get pods -n boutique-a -l app=productcatalogservice --watch           # en E2, el pod que muere y el que nace; en E2b, nada cambia
```

Y en Grafana, el panel [Recovery (MTTR)](../observability/README.es.md#grafana).

**A mano, sin carga:** con la tienda abierta en el navegador se ve lo que nota un usuario. En A, unos segundos de error; en C, nada.

```sh
kubectl port-forward -n boutique-a svc/frontend 8082:80       # http://localhost:8082
kubectl create -n boutique-a -f chaos/e2-pod-kill.yaml        # en otro terminal: el fallo
kubectl delete -n boutique-a -f chaos/e2-pod-kill.yaml        # y se borra el experimento
```

Chaos Mesh tiene una página web para lanzar fallos a mano. Aquí está apagada: todos salen de git.

## Lo que mira inject.py

`kubectl` dice `created` de cualquier experimento bien escrito, aunque no haga nada (fallo 39). Por eso una ejecución solo vale si:

- el fallo **llegó a su pod** en menos de 15 s;
- después de un pod-kill, hay **un pod nuevo listo**;
- un fallo gris **terminó a su hora**, y su pod estuvo listo todo el rato.

Si algo no es como debe, la ejecución termina con `NOT VALID` y el motivo, y se repite. El momento del fallo, desde el que cuentan todos los tiempos de recuperación, es el que Chaos Mesh escribe en su log, al milisegundo.

## Decisiones

- **Un script, y no un Workflow de Chaos Mesh:** el fallo tiene que caer en el minuto 2 de lo que mide k6, y el Workflow cuenta desde que se crea, no desde que arranca k6.
- **Solo toca los namespaces con la anotación del componente [`chaos`](../kustomize/components/chaos/kustomization.yaml),** y su agente solo está en los nodos de la tienda.
- **Es una limitación:** ese filtro lo respeta el propio controlador, no Kubernetes, y su cuenta puede borrar cualquier pod. Se acepta en un clúster que dura una sesión, no en uno de producción.
- **Argo CD instala Chaos Mesh, pero nunca un experimento:** lo volvería a crear cada vez que se borrara.

Las medidas, en la [nota](../docs/notes/chaos.md); cómo sale mal sin avisar, en el [catálogo](../docs/fault-catalog.md) (del 39 al 42).
