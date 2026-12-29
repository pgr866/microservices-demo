# Los fallos del experimento (Chaos Mesh)

*[English](README.md)*

[Chaos Mesh](https://chaos-mesh.org) provoca los fallos de la campaña mientras corre la carga. Las medidas y por qué es así están en la [nota](../docs/notas/chaos.md); cómo sale mal sin avisar, en el [catálogo](../docs/fault-catalog.md) (del 39 al 42). El intruso y el vecino ruidoso no están aquí, porque son pods: [`isolation/`](../isolation/README.es.md).

| Archivo | Qué es |
|---|---|
| [`e2-pod-kill.yaml`](e2-pod-kill.yaml) | **E2:** mata un pod del catálogo |
| [`e2b-gray.yaml`](e2b-gray.yaml) | **E2b, un fallo gris:** durante 90 s, un pod del catálogo no contesta a quienes lo llaman, y Kubernetes lo ve tan sano como siempre |
| [`inject.py`](inject.py) | Provoca uno de los dos en su momento, apunta cuándo fue y si ocurrió, y lo borra |

Con el escenario en marcha ([`argocd/README.es.md`](../argocd/README.es.md#un-escenario)), desde la raíz del repositorio:

```sh
FAULT=chaos/e2-pod-kill.yaml k6/run.sh boutique-a a-1     # la carga, el testigo y el fallo en el minuto 2 de la medida
FAULT=chaos/e2b-gray.yaml k6/run.sh boutique-c c-1
kubectl get podchaos,networkchaos -A                      # lo que está activo
```

Deja en `results/<ejecución>/` lo que pasó (`fault.json`) y lo que costó (`mttr.json`, de [`k6/mttr.py`](../k6/mttr.py)).

## Lo que mira inject.py

`kubectl` dice `created` de cualquier experimento bien escrito, aunque no haga nada. Por eso una ejecución solo vale si:

- el fallo **llegó a su pod** en menos de 15 s;
- después de un pod-kill, hay **un pod nuevo listo**;
- un fallo gris **terminó a su hora**, y su pod estuvo listo todo el rato.

Si algo no es como debe, la ejecución termina con `NOT VALID` y el motivo, y se repite. El momento del fallo, desde el que cuentan todos los tiempos de recuperación, es el que Chaos Mesh escribe en su log, al milisegundo.

Argo CD instala Chaos Mesh, pero nunca un experimento: lo volvería a crear cada vez que se borrara.
