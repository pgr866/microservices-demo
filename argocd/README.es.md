# Lo que Argo CD despliega

*[English](README.md)*

[Argo CD](https://argo-cd.readthedocs.io) corre dentro del clúster, lo compara con lo que dice este repositorio y lo deja igual. Esta carpeta le dice qué desplegar.

| Archivo | Qué es |
|---|---|
| [`tools.yaml`](tools.yaml), [`tools/`](tools/README.es.md) | Las herramientas: Prometheus y Grafana, Chaos Mesh, k6, Istio, Kyverno, cert-manager y, en kind, metrics-server |
| [`scenarios.yaml`](scenarios.yaml), [`scenarios/`](scenarios/README.es.md) | La lista de escenarios, y producción cuando la hay |
| [`projects.yaml`](projects.yaml) | Lo que Argo CD puede leer, y dónde puede escribir |
| [`scenario.py`](scenario.py) | Despliega un escenario, lo quita y lo comprueba |

Tres palabras de Argo CD:

- **Application:** una carpeta de git, o un chart, que va a un namespace. `tools` y `scenarios` son aplicaciones que contienen otras.
- **ApplicationSet:** una plantilla que escribe una aplicación para cada escenario de una lista.
- **Wave** (oleada): el orden. Lo que está en la oleada 1 espera a que la 0 esté lista.

## Las herramientas

[`kind/up.sh`](../kind/up.sh) instala Argo CD, y Argo CD las herramientas, con los ajustes de [`values/`](../values/README.es.md). Siguen a `main` solas: un commit llega en menos de 3 min, y lo que se cambia a mano se deshace.

```sh
kubectl get applications -n argocd     # listas cuando cada herramienta está Synced y Healthy
```

## Un escenario

```sh
python3 argocd/scenario.py up boutique-a        # desde cero: de 20 a 45 s
k6/run.sh boutique-a a-1                        # una ejecución (k6/README.es.md)
python3 argocd/scenario.py down boutique-a
```

Los escenarios no siguen a git solos, para que ningún commit cambie la tienda en mitad de una medida ([ADR 0008](../docs/adr/0008-scenarios-deployed-on-request.md)). Hasta `up`, los suyos están `OutOfSync` y `Missing`, y es lo correcto.

`Synced` y `Healthy` no dicen que la tienda funcione (fallos 43 y 48 del [catálogo](../docs/fault-catalog.md)). `scenario.py check` mira además que nadie haya cambiado nada a mano, que estén todas las réplicas con su proxy y que no quede ningún pod de una prueba.

**El staging** del CD, `boutique-staging`, es uno más de la lista. Su job lo despliega y lo borra ([ADR 0030](../docs/adr/0030-the-staging-and-the-way-into-the-cluster.md)).

## Producción

[Todas las medidas del proyecto en uso a la vez](../kustomize/overlays/production/kustomization.yaml), en `boutique-production`, con su [entrada pública](../entrance/README.es.md). Por defecto no hay ninguna, y la campaña se niega a medir con ella ([ADR 0040](../docs/adr/0040-production-is-a-scenario-of-its-own.md)). Para tenerla, y con `false` para quitarla:

```sh
kubectl patch application scenarios -n argocd --type=merge -p '{"spec":{"source":{"helm":{"valuesObject":{"production":true}}}}}'
kubectl get application boutique-production entrance -n argocd     # en marcha cuando las dos están Synced y Healthy, en menos de un minuto
```

Sigue a `main` sola, como las herramientas.

## La página web

Solo para mirar, sin contraseña, en `http://localhost:8080`:

```sh
kubectl port-forward -n argocd svc/argocd-server 8080:80
```

## Otra revisión

Argo CD solo ve lo que hay en GitHub. Para probar una rama, o para congelar la campaña en un tag, la revisión se cambia en el clúster, y los archivos siempre dicen `main`:

```sh
kind/up.sh feat/x     # todo lee esa rama
kind/up.sh            # vuelta a main, antes de borrar la rama
```

## Hasta dónde llega

Cada aplicación pertenece a un proyecto, y se rechaza si pide algo fuera de él: un escenario solo puede escribir en `boutique-*`, y una herramienta, en su namespace. Eso frena un error, no a una persona: Argo CD puede hacer cualquier cosa en el clúster, así que quien puede hacer push a `main` manda en él.

## En AKS

Terraform instala Argo CD y aplica los mismos archivos ([`terraform/argocd`](../terraform/argocd/main.tf)), y les dice que es AKS. Con eso cuenta también [`values/aks/`](../values/aks/README.es.md), y la entrada pública tiene una dirección de internet.
