# Lo que Argo CD despliega

*[English](README.md)*

**GitOps:** lo que debe haber en el clúster está en git, y un programa dentro del clúster lo hace cumplir. Cambiar algo es un commit, y volver atrás, deshacerlo. Ese programa es [Argo CD](https://argo-cd.readthedocs.io), y esta carpeta le dice qué desplegar.

| Archivo | Qué es |
|---|---|
| [`tools.yaml`](tools.yaml), [`tools/`](tools/README.es.md) | Las herramientas: Prometheus y Grafana, Chaos Mesh, k6, Istio, Kyverno, cert-manager y, en kind, metrics-server |
| [`scenarios.yaml`](scenarios.yaml), [`scenarios/`](scenarios) | La lista de escenarios, y producción cuando la hay |
| [`projects.yaml`](projects.yaml) | Lo que Argo CD puede leer, y dónde puede escribir |
| [`scenario.py`](scenario.py) | Despliega un escenario, lo quita y lo comprueba |

## Cómo funciona

- **Pull:** Argo CD va a buscar los cambios a GitHub, cada ~3 min. La conexión sale del clúster y nadie entra en él: por eso funciona en kind.
- **Application:** el objeto que le dice qué desplegar y dónde: qué carpeta del repositorio, en qué revisión (rama, tag o commit) y en qué namespace. Por ejemplo, `kustomize/overlays/b` de `main` en `boutique-b`.
- **`Synced`:** el clúster tiene lo que dice git, solo en los campos que git escribe.
- **`Healthy`:** funciona según Kubernetes. **Ninguno de los dos dice que la tienda funcione:** con el catálogo a 0 réplicas siguió `Synced` y `Healthy` mientras el usuario veía errores 503 (fallo 43).
- **Sincronización automática:** aplica solo cada commit nuevo. Con **`selfHeal`**, lo que se cambia a mano vuelve a lo que dice git; con **`prune`**, lo que se borra de git se borra del clúster.
- **App-of-apps:** una Application que contiene otras. Se instala `tools`, y crea las de Prometheus, Istio…
- **ApplicationSet:** una plantilla y una lista. Escribe una Application para cada escenario.
- **Wave** (oleada): el orden. Lo que está en la oleada 1 espera a que la 0 esté lista.
- **AppProject:** los permisos de un grupo de Applications: de qué repositorios leen y en qué namespaces escriben.

## Las herramientas

[`kind/up.sh`](../kind/up.sh) instala Argo CD, y Argo CD las herramientas, con los ajustes de [`values/`](../values/README.es.md). Siguen a `main` solas.

```sh
kubectl get applications -n argocd     # listas cuando cada herramienta está Synced y Healthy
```

## Un escenario

```sh
python3 argocd/scenario.py up boutique-a        # desde cero: de 20 a 45 s
python3 argocd/scenario.py check boutique-a     # si es lo que dice git, sin nada cambiado a mano
kubectl get pods -n boutique-a
kubectl port-forward -n boutique-a svc/frontend 8082:80      # la tienda, en http://localhost:8082
k6/run.sh boutique-a a-1                        # una ejecución (k6/README.es.md)
python3 argocd/scenario.py down boutique-a      # lo borra, con su namespace
```

Los que hay: `boutique-a`, `-b`, `-c`, `-d`, `-a0` y `-c-prime` ([qué lleva cada uno](../kustomize/README.es.md#los-escenarios)).

- **No siguen a git solos** ([ADR 0008](../docs/adr/0008-scenarios-deployed-on-request.md)): un commit en mitad de una prueba cambiaría la tienda, y `selfHeal` desharía el fallo que se provoca. Hasta `up`, están `OutOfSync` y `Missing`, y es lo correcto.
- **Solo existe el que se está midiendo.** Los demás gastarían CPU a su lado.
- **`check` mira lo que Argo CD no dice:** que nadie haya cambiado nada a mano, que estén todas las réplicas con su proxy y que no quede ningún pod de una prueba. `k6/run.sh` lo llama antes y después de cada ejecución.

**El staging** del CD, `boutique-staging`, es uno más de la lista. Su job lo despliega y lo borra ([`ci/`](../ci/README.es.md#el-staging)).

## Producción

[Todas las medidas del proyecto en uso a la vez](../kustomize/overlays/production/kustomization.yaml), en `boutique-production`, con su [entrada pública](../entrance/README.es.md). Por defecto no hay ninguna, y la campaña se niega a medir con ella ([ADR 0040](../docs/adr/0040-production-is-a-scenario-of-its-own.md)). Para tenerla, y con `false` para quitarla:

```sh
kubectl patch application scenarios -n argocd --type=merge -p '{"spec":{"source":{"helm":{"valuesObject":{"production":true}}}}}'
kubectl get application boutique-production entrance -n argocd     # en marcha cuando las dos están Synced y Healthy, en menos de un minuto
kubectl port-forward -n boutique-production svc/frontend 8082:80   # la tienda, en http://localhost:8082
```

**Sigue a `main` sola,** como las herramientas: fusionar la pull request del CD es desplegar. En kind, un cambio de git llegó con 80 páginas por segundo sin un solo fallo en 11.193 páginas.

### El autoescalador

El **HPA** (*HorizontalPodAutoscaler*) es un objeto que nombra un Deployment, un mínimo y un máximo de pods, y un objetivo de uso de CPU, en porcentaje de lo que reserva cada pod. Cada 15 s, un controlador calcula cuántos pods dejarían el uso en el objetivo y escribe ese número en el Deployment. Es **horizontal** porque cambia cuántos pods hay, no lo grande que es cada uno.

**Un ejemplo:** dos pods de `frontend` reservan 100m y usan 90m, un 90 %. Con un objetivo del 80 %, pide 2 × 90 / 80 = 2,25, y redondea a 3. Añade pods en cuanto hacen falta; para quitarlos espera 5 min.

- **Solo en producción, y solo en `frontend`** ([`autoscaler.yaml`](../kustomize/overlays/production/autoscaler.yaml)): de 2 a 4 pods, al 80 %. En AKS solo caben 3.
- **Fuera del experimento, a propósito:** el número de pods cambiaría solo, y cada ejecución mediría un escenario distinto. Y no ayuda contra los fallos que se miden: tarda ~50 s en añadir un pod, y tras un pod-kill el nuevo está listo en 3-5 s.
- **Mira la CPU de la app, no la del pod:** el proxy usa tanta o más, y haría añadir pods de más (fallo 71).
- **`metrics-server`** le dice cuánta CPU usa cada pod. AKS lo trae; en kind lo instala Argo CD.
- **Se pelearía con Argo CD,** porque los dos escriben el número de pods. Por eso en producción git no lo dice, y lo decide el HPA (fallo 72).

**Verlo trabajar,** en kind y con el escenario D, porque la carga no puede llegar a producción (~5 min):

```sh
python3 argocd/scenario.py up boutique-d
kubectl create -n boutique-d -f kustomize/overlays/production/autoscaler.yaml
WARMUP=1m RATES=20,120 k6/run.sh boutique-d hpa calibration
```

Y mientras, en otro terminal, el uso que lee y los pods que pide:

```sh
kubectl get hpa frontend -n boutique-d --watch
```

A 20 páginas por segundo usa un 18 % de lo que reserva, y se queda con 2 pods. A 120 pasa del 100 %, y pide un tercero, que lo baja al 74 %. Al final, `run.sh` dice `NOT VALID`, y tiene razón: con más pods, D no es lo que dice git. Para dejarlo como estaba, `scenario.py down`. La demo entera, en la [nota](../docs/notes/autoscaling.md).

## La página web

Solo para mirar, sin contraseña, en <http://localhost:8080>:

```sh
kubectl port-forward -n argocd svc/argocd-server 8080:80
```

- **La portada** tiene una tarjeta por aplicación, con sus dos estados. A la izquierda se filtran.
- **Al entrar en una,** el árbol de todo lo que ha desplegado, con la salud de cada objeto: el Deployment, su ReplicaSet y sus pods. Al pulsar uno salen su YAML, sus eventos y su log. *Sync Status* dice el commit, y *Diff*, lo que cambia respecto a git.
- **Los botones** *Sync* o *Delete* están, pero los rechaza: se entra como lector.

## Otra revisión

Argo CD solo ve lo que hay en GitHub. Para probar una rama, o para congelar la campaña en un tag, la revisión se cambia en el clúster, y los archivos siempre dicen `main`:

```sh
kind/up.sh feat/x     # todo lee esa rama
kind/up.sh            # vuelta a main, antes de borrar la rama
```

## Lo que lo hace fiable

- **El ApplicationSet crea y actualiza, pero nunca borra** (`create-update`). Sin eso, quitar un escenario de la lista borró su tienda en 30 s (fallo 46).
- **Las oleadas esperan a `Synced`, no solo a `Healthy`.** istiod salía sano antes de terminar de instalarse, y un escenario se desplegó sin proxies (fallo 48).
- **Cada reintento vuelve a leer git** (`refresh`). Sin él, seguía reintentando un commit malo ya arreglado: 322 s de caída en vez de 34 (fallo 44).
- **Los proyectos no están entre lo que Argo CD despliega:** los aplica `kind/up.sh` (en AKS, Terraform). Si no, un commit podría ampliarse sus propios permisos.
- **No toca lo que crean los scripts:** ni los experimentos de Chaos Mesh, excluidos en sus ajustes, ni los Jobs de k6.

**Hasta dónde llega:** un escenario solo puede escribir en `boutique-*`, y una herramienta, en su namespace. Eso frena un error, no a una persona: Argo CD puede hacer cualquier cosa en el clúster, así que quien puede hacer push a `main` manda en él. Por eso `main` solo acepta pull requests con el CI en verde.

## En AKS

Terraform instala Argo CD y aplica los mismos archivos ([`terraform/argocd`](../terraform/argocd/main.tf)), y les dice que es AKS. Con eso cuenta también [`values/aks/`](../values/aks), y la entrada pública tiene una dirección de internet. Las mismas órdenes, con `--context boutique-aks` ([una sesión](../terraform/README.es.md#una-sesión)).

Por qué es así, en la [nota](../docs/notes/argocd.md); los fallos, con su número, en el [catálogo](../docs/fault-catalog.md).
