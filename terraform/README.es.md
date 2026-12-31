# El Azure del experimento

*[English](README.md)*

Todo lo que se crea en Azure, como código, y cómo se hace una sesión de principio a fin.

| | Qué es | Vive | Cuesta |
|---|---|---|---|
| [`bootstrap.sh`](bootstrap.sh) | Lo que Terraform necesita para empezar: el almacén de su estado, la identidad de GitHub, y quién puede hacer qué | Siempre | Céntimos al mes |
| [`budget/`](budget) | Un correo al 50 y al 80 % del crédito | Siempre | Nada |
| [`cluster/`](cluster) | La red, el clúster y sus tres máquinas. Lo que esta cuenta no puede tener está en [`limits.tf`](cluster/limits.tf) | Una sesión | **0,40 € la hora** |
| [`argocd/`](argocd) | Argo CD, con los tres archivos de [`argocd/`](../argocd/README.es.md). Lo demás lo trae él de git | Lo que el clúster | Nada |

## Cómo funciona

- **IaC** (*Infrastructure as Code*): la infraestructura descrita en ficheros de git, que una herramienta crea, cambia y destruye.
- **Terraform** es esa herramienta. **`plan`** calcula qué cambiaría comparando el código con lo que existe, **`apply`** lo hace y **`destroy`** borra todo lo de la carpeta.
- **Estado** (*state*): el fichero donde apunta qué creó. Sin él, querría crearlo todo otra vez mientras lo que existe sigue costando. Se guarda en un almacén de Azure, con bloqueo, versiones y 30 días para recuperar lo borrado.
- **Una carpeta, con su propio estado, por cada cosa que nace y muere junta,** porque `destroy` borra todo lo de la suya ([ADR 0018](../docs/adr/0018-terraform-by-what-lives-together.md)). Si el aviso de gasto estuviera con el clúster, el primer `destroy` se lo llevaría.
- **AKS** (*Azure Kubernetes Service*): Kubernetes gestionado. Microsoft lleva el plano de control, gratis y fuera de nuestro alcance, y se pagan las máquinas.

## Lo que Azure no deja, y lo que decidió

La cuenta es **Azure for Students**. Sus límites no se pueden ampliar sin pasar a pago por uso, y eso quitaría lo único que de verdad frena el gasto: con el crédito acabado, Azure lo apaga todo y no cobra nada. De estos límites salen varias decisiones del proyecto.

| El límite | Lo que decidió |
|---|---|
| **91 $ de crédito** (unos 83 €), que caducan el 12 de noviembre de 2027 | El 90 % del trabajo va en kind, gratis. En Azure no se desarrolla, se comprueba. El clúster dura una sesión: encendido serían ~290 € al mes, todo el crédito en nueve días |
| **El gasto se ve con 8-24 h de retraso** | El aviso de [`budget/`](budget) no sirve de freno en una sesión. La red de seguridad es un temporizador que destruye el clúster a una hora fija |
| **6 CPU por región** | Tres máquinas de 2 CPU, y no las cuatro que se pensaron ([ADR 0017](../docs/adr/0017-three-machines-in-aks.md)). Dos para la tienda, para que cada réplica de C y D tenga la suya, y **una para todo lo demás**: k6, Prometheus, Argo CD, Istio y Kyverno la comparten. Es una limitación del experimento |
| | Solo está desplegado el escenario que se mide |
| | Sin autoescalado de máquinas ni actualización del clúster: las dos cosas piden una más. No se actualiza, se crea otra vez |
| **4 CPU por familia de máquinas** | No pueden ser tres iguales: dos `D2ds_v4` (8 GB) para la tienda, y una `E2ds_v4` (16 GB) para las herramientas, que necesitan más memoria |
| **Solo cinco regiones, y solo dos con esas máquinas** | Spain Central, con Belgium Central de reserva (un 8 % más cara) |
| **Las máquinas que ofrece** | Ni las v5, que salen en la lista con límite 0, ni la serie B, que ahorra CPU cuando descansa y la gasta después: la misma carga no costaría dos veces lo mismo |
| **De cada 2 CPU quedan 1.900m, y Azure mete ahí sus pods** | Cada herramienta reserva lo que se midió que usa. Fuera los drivers de disco (70m por máquina) y *workload identity* (200m), que nadie usa. El CI suma [si cabe](#qué-cabe) |
| **Se queda 20 MB de memoria por cada pod que la máquina podría tener** | `max_pods` escrito: 50 en las de la tienda y 60 en la otra. Con los 250 de serie, se quedaría con un cuarto de la memoria |
| **50 GB de disco en la caché de la máquina** | El sistema va ahí, más rápido y sin pagar un disco aparte |
| **3 direcciones públicas** | Se usan 2: la salida del clúster y la entrada de producción |
| **Borrar exige haber entrado con doble verificación,** y crear, no (es una política de la universidad) | Antes de crear nada se comprueba que el pase la lleva. Si no, se podría crear y no borrar |
| **El directorio es el de la universidad,** y no deja crear grupos | Los permisos se dan a personas y a la identidad de GitHub, sobre los grupos de recursos |
| **El plano de control no se ve** | Son dos copias del API server, y sus contadores saltan de una a otra: lo que tarda la admisión se mide en Kyverno e istiod (fallo 59) |
| **El Cilium lo pone Microsoft,** y no se configura | kind se configura como el suyo, y no al revés. Sin Hubble, que allí es de pago. El circuit breaker lo da Istio |
| **Nada asegura que haya máquinas libres** | La zona y la región se cambian con una variable |

Lo que la cuenta no permite se rechaza en el plan ([`limits.tf`](cluster/limits.tf)), y no tras 10 minutos creando el clúster.

**Verlo en Azure,** tras `az login`. Solo leen, y no cuestan:

```sh
az vm list-usage --location spaincentral -o table                                # las CPU por región y por familia: usadas y límite
az vm list-skus --location spaincentral --size Standard_D2 --all -o table        # qué máquinas ofrece; Restrictions dice las que no
az network list-usages --location spaincentral -o table                          # las direcciones públicas
az aks get-versions --location spaincentral -o table                             # las versiones de Kubernetes
az policy assignment list --query "[].displayName" -o tsv                        # las políticas de la universidad
```

El crédito y el gasto, en el [portal](https://portal.azure.com): *Cost Management* → *Cost analysis*, por recurso.

### Qué cabe

Lo que reservan los pods en la máquina más llena de la tienda, con el escenario D y el vecino ruidoso, de los **1.900m** que da:

| | CPU |
|---|---|
| Los pods de Azure (Cilium, la red y lo que la conecta con el plano de control) | 300m |
| Nuestros dos agentes (Istio y Chaos Mesh) | 20m |
| Un pod de cada uno de los diez servicios, con su proxy | 1.310m |
| El vecino ruidoso | 200m |
| **Total** | **1.830m: quedan 70** |

- **Lo suma el CI en cada pull request** ([`ci/check.sh`](../ci/check.sh)): si algo deja de caber, no se fusiona.
- **Azure cambia lo suyo sin avisar:** 240m en la sesión 1 y 300m en la 2. Es lo primero que hay que mirar en cada sesión.
- **En la máquina de las herramientas** quedan ~210m con la carga y el testigo.
- **Producción** reserva 2.690m de los 3.160m libres entre las dos. Por eso `frontend` solo llega a 3 pods allí, y en el staging cada app reserva 10m.

## El clúster

- **Las tres máquinas, en la misma zona:** entre dos edificios cada llamada tarda un poco más, y qué pod cae dónde cambiaría en cada despliegue.
- **El pool `app` tiene taint,** como en kind. El pool `carga` no, para que caiga ahí lo que no elige ninguno.
- **Nada cambia solo entre sesiones:** Kubernetes 1.36.4, el mismo parche que kind, y sin actualizaciones automáticas, ni las semanales del sistema de las máquinas, que Azure trae encendidas.
- **Sin la cuenta de administrador de AKS,** que no se podría revocar. Se entra con **Entra ID** (el directorio de cuentas de Azure), y lo que cada uno puede hacer dentro es un permiso de Azure.
- **Sin registro de imágenes en Azure:** AKS descarga las mismas que kind, del de GitHub ([ADR 0027](../docs/adr/0027-aks-reads-the-registry-of-github.md)).

## GitHub entra sin contraseña

- **OIDC** (*OpenID Connect*): GitHub firma un papel que dice qué job es, y Azure lo cambia por un token temporal. No hay ninguna contraseña guardada.
- **El entorno `azure` de GitHub** exige la aprobación del autor y solo admite `main`. Azure comprueba la firma, y que el papel diga exactamente este repositorio y ese entorno.
- **Dos puertas con dos guardias:** GitHub decide quién recibe el papel, y Azure a quién cree. **Azure no ve ni la rama ni la aprobación:** si alguien quitara esas reglas en GitHub, seguiría abriendo. Las pone `bootstrap.sh`.
- **Permisos mínimos:** cuatro, todos dentro de sus grupos: el estado, crear y destruir el clúster, administrarlo por dentro, y dar un único permiso, el del clúster sobre su red.

[`infra.yaml`](../.github/workflows/infra.yaml) crea y destruye así el clúster y Argo CD, a mano. **Crear pide dos aprobaciones,** para leer el plan antes de aprobar lo que cuesta; destruir, una.

## Sin gastar nada

```sh
ci/run.sh                                                    # el formato, y si el código vale; sin cuenta
gh workflow run infra.yaml -R pgr866/microservices-demo      # el plan: qué crearía, contra el Azure de verdad
```

## Una sesión

La primera, el 5 de diciembre de 2026, tuvo las máquinas encendidas 56 minutos, ~0,52 € ([cómo fue](../docs/notes/azure-session.md#the-first-session)). La segunda, el 29 de diciembre de 2026, fue la primera que creó y destruyó GitHub: 4 h 11 min de máquinas, ~1,70 € ([cómo fue](../docs/notes/azure-session.md#the-second-session)).

**1. Entrar,** con la cuenta de la universidad y su segundo factor:

```sh
az login
az account get-access-token --query accessToken -o tsv | cut -d. -f2 | tr '_-' '/+' | base64 -d 2>/dev/null | grep -o '"amr":[^]]*]'
```

El navegador se abre solo. No con `--use-device-code`: desde diciembre de 2026 la universidad no deja entrar con un código («You don't have access to this»). La segunda línea tiene que decir `mfa`. **No sigas sin eso:** una política de la universidad deja crear sin el segundo factor, y se niega a borrar.

**2. El arranque,** para ver que no ha cambiado nada:

```sh
terraform/bootstrap.sh
```

**3. La red de seguridad:** un temporizador de este ordenador que destruye el clúster a una hora fija, por si se pierde la sesión. El ordenador tiene que seguir encendido, abierto y enchufado, y sin reiniciarse.

```sh
export ARM_SUBSCRIPTION_ID=$(az account show --query id -o tsv)
terraform -chdir=terraform/cluster init -backend-config=../state.tfbackend
systemd-run --user --unit=boutique-net --on-calendar='2027-01-09 18:30' --setenv=PATH --setenv=ARM_SUBSCRIPTION_ID \
  terraform -chdir="$PWD/terraform/cluster" destroy -auto-approve
systemctl --user list-timers boutique-net.timer      # cuándo salta
```

**4. Crearlo.** En la [página de la ejecución](https://github.com/pgr866/microservices-demo/actions/workflows/infra.yaml), aprueba `plan` y lee lo que crearía: 6 que añadir, 0 que cambiar, 0 que destruir, con una `Standard_E2ds_v4` y dos `Standard_D2ds_v4`. Solo entonces, aprueba `create`: **desde ese momento, 0,40 € la hora.** El clúster tarda ~7 min, y lo que trae Argo CD, ~6 más.

```sh
gh workflow run infra.yaml -R pgr866/microservices-demo -f do=create -f revision=main      # en la campaña, su tag
```

**5. Entrar en el clúster,** sin dejar `kubectl` apuntando a él, para que nada hecho a mano vaya al clúster equivocado:

```sh
eval "$(terraform -chdir=terraform/cluster output -raw credentials)"
kubectl config use-context kind-boutique
kubectl --context boutique-aks get applications -n argocd      # todo menos los escenarios, Synced y Healthy
kubectl --context boutique-aks describe nodes | grep -A6 'Allocated resources'      # cuánto hay reservado en cada máquina
```

Todas las órdenes de los demás README valen aquí con `--context boutique-aks`, también las de las páginas web: `kubectl --context boutique-aks port-forward …`. Los scripts (`scenario.py`, `k6/run.sh`, `campaign.py`) usan el clúster al que apunta `kubectl`: para lanzarlos contra AKS, `kubectl config use-context boutique-aks`, y al acabar, la vuelta a `kind-boutique`.

**6. Para lo que es la sesión.** Una ronda de la campaña, de [`campaign/README.es.md`](../campaign/README.es.md#desde-github). Y el CD, con [producción](../argocd/README.es.md#producción), que tiene que irse antes de medir nada:

```sh
kubectl --context boutique-aks patch application scenarios -n argocd --type=merge -p '{"spec":{"source":{"helm":{"valuesObject":{"production":true}}}}}'
gh workflow run staging.yaml -R pgr866/microservices-demo      # B con las imágenes de la pull request de los digests, sus pruebas, y nada
```

Mientras tanto la tienda está en <https://boutique-tfm.spaincentral.cloudapp.azure.com>. Si el staging pasó, fusionar la pull request lleva las imágenes a producción en menos de 3 min. Al final, la primera orden otra vez, con `false`.

**7. Destruirlo, y mirar que no queda nada.** `Destroy complete!` solo habla de lo que está en el estado:

```sh
gh workflow run infra.yaml -R pgr866/microservices-demo -f do=destroy
az resource list --query "[].{name:name, type:type, group:resourceGroup}" -o table
systemctl --user stop boutique-net.timer
az logout
```

Tiene que haber tres cosas: el almacén y la identidad, en `boutique-state`, y el `NetworkWatcher` que Azure crea solo, que es gratis. El coste llega al día siguiente, en el portal.

## Si algo sale mal

| Qué | Qué hacer |
|---|---|
| GitHub no puede crearlo o destruirlo | Lo mismo desde este ordenador, después de los pasos 1 y 3: `terraform -chdir=terraform/cluster apply`, que enseña el plan y pregunta. Para Argo CD, `terraform -chdir=terraform/argocd init -backend-config=../state.tfbackend`, y `apply -var revision=main` |
| Se para a mitad | Lo que creó está en el estado, y cuesta. La misma ejecución otra vez sigue desde ahí |
| No hay máquinas libres (`AllocationFailed`, `SkuNotAvailable`) | Desde este ordenador, con `-var zone=2`, y después con `-var location=belgiumcentral` |
| El estado está bloqueado | Si no hay nadie con él: `terraform -chdir=terraform/cluster force-unlock <el número que dice>` |
| Deja un `errored.tfstate` | **No lo borres:** es el único que sabe lo que se creó. `terraform state push errored.tfstate` |
| Se rechaza `destroy` (`RequestDisallowedByPolicy`) | El pase no tenía el segundo factor: `az logout`, y el paso 1 |
| Se pierde este ordenador con el clúster encendido | Desde cualquier dispositivo, el portal: el clúster `boutique`, *Delete* (eliminar) |

Por qué es así, y dónde falla sin avisar, en la [nota](../docs/notes/terraform.md).
