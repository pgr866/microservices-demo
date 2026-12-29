# El Azure del experimento

*[English](README.md)*

Todo lo que se crea en Azure, como código. Por qué es así, y dónde falla sin avisar: [la nota](../docs/notas/terraform.md). Por qué tres máquinas, y por qué estas carpetas: ADR [0017](../docs/adr/0017-three-machines-in-aks.md) y [0018](../docs/adr/0018-terraform-by-what-lives-together.md).

| | Qué es | Vive | Cuesta |
|---|---|---|---|
| [`bootstrap.sh`](bootstrap.sh) | Lo que Terraform necesita para empezar: el almacén de su estado, la identidad de GitHub, y quién puede hacer qué | Siempre | Céntimos al mes |
| [`budget/`](budget) | Un correo al 50 y al 80 % del crédito | Siempre | Nada |
| [`cluster/`](cluster) | La red, el clúster y sus tres máquinas. Lo que esta cuenta no puede tener está en [`limits.tf`](cluster/limits.tf) | Una sesión | **0,40 € la hora** |
| [`argocd/`](argocd) | Argo CD, con los tres archivos de [`argocd/`](../argocd/README.es.md). Lo demás lo trae él de git | Lo que el clúster | Nada |

[`infra.yaml`](../.github/workflows/infra.yaml) crea y destruye el clúster y Argo CD, desde GitHub y sin ninguna contraseña ([cómo entra](../docs/notas/terraform.md#how-github-gets-in-without-a-password)). `ci/run.sh` lo comprueba todo sin una cuenta.

## Una sesión

La primera, el 5 de diciembre de 2026, tuvo las máquinas encendidas 56 minutos, ~0,52 € ([cómo fue](../docs/notas/azure-session.md#the-first-session)). La segunda, el 29 de diciembre de 2026, fue la primera que creó y destruyó GitHub: 4 h 11 min de máquinas, ~1,70 € ([cómo fue](../docs/notas/azure-session.md#the-second-session)).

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

**4. Crearlo.** En la página de la ejecución, aprueba `plan` y lee lo que crearía: 6 que añadir, 0 que cambiar, 0 que destruir, con una `Standard_E2ds_v4` y dos `Standard_D2ds_v4`. Solo entonces, aprueba `create`: **desde ese momento, 0,40 € la hora.** El clúster tarda ~7 min, y lo que trae Argo CD, ~6 más.

```sh
gh workflow run infra.yaml -f do=create -f revision=main      # en la campaña, su tag
```

**5. Entrar en el clúster,** sin dejar `kubectl` apuntando a él, para que nada hecho a mano vaya al clúster equivocado:

```sh
eval "$(terraform -chdir=terraform/cluster output -raw credentials)"
kubectl config use-context kind-boutique
kubectl --context boutique-aks get applications -n argocd      # todo menos los escenarios, Synced y Healthy
```

**6. Para lo que es la sesión.** Una ronda de la campaña, de [`campaign/README.es.md`](../campaign/README.es.md#desde-github). Y el CD, con [producción](../argocd/README.es.md#producción), que tiene que irse antes de medir nada:

```sh
kubectl --context boutique-aks patch application scenarios -n argocd --type=merge -p '{"spec":{"source":{"helm":{"valuesObject":{"production":true}}}}}'
gh workflow run staging.yaml      # B con las imágenes de la pull request de los digests, sus pruebas, y nada
```

Mientras tanto la tienda está en <https://boutique-tfm.spaincentral.cloudapp.azure.com>. Si el staging pasó, fusionar la pull request lleva las imágenes a producción en menos de 3 min. Al final, la primera orden otra vez, con `false`.

**7. Destruirlo, y mirar que no queda nada.** `Destroy complete!` solo habla de lo que está en el estado:

```sh
gh workflow run infra.yaml -f do=destroy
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
