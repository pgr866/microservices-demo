# The Azure of the experiment

*[Español](README.es.md)*

Everything that is created in Azure, as code. Why it is so, and where it fails without a word: [the note](../docs/notas/terraform.md). Why three machines, and why these folders: ADR [0017](../docs/adr/0017-three-machines-in-aks.md) and [0018](../docs/adr/0018-terraform-by-what-lives-together.md).

| | What it is | Lives | Costs |
|---|---|---|---|
| [`bootstrap.sh`](bootstrap.sh) | What Terraform needs to begin: the storage of its state, the identity of GitHub, and who may do what | Always | Cents a month |
| [`budget/`](budget) | An email at 50 and at 80 % of the credit | Always | Nothing |
| [`cluster/`](cluster) | The network, the cluster and its three machines. What this account can't have is in [`limits.tf`](cluster/limits.tf) | One session | **0.40 € an hour** |
| [`argocd/`](argocd) | Argo CD, with the three files of [`argocd/`](../argocd/README.md). It brings the rest from git | As long as the cluster | Nothing |

[`infra.yaml`](../.github/workflows/infra.yaml) creates and destroys the cluster and Argo CD, from GitHub and without any password ([how it gets in](../docs/notas/terraform.md#how-github-gets-in-without-a-password)). `ci/run.sh` checks all of it without an account.

## A session

The first one, on 5 December 2026, had the machines on for 56 minutes, ~0.52 € ([how it went](../docs/notas/azure-session.md#the-first-session)). The second, on 29 December 2026, was the first one that GitHub created and destroyed: 4 h 11 min of machines, ~1.70 € ([how it went](../docs/notas/azure-session.md#the-second-session)).

**1. Enter,** with the account of the university and its second factor:

```sh
az login
az account get-access-token --query accessToken -o tsv | cut -d. -f2 | tr '_-' '/+' | base64 -d 2>/dev/null | grep -o '"amr":[^]]*]'
```

The browser opens by itself. Not with `--use-device-code`: since December 2026 the university lets nobody in with a code («You don't have access to this»). The second line has to say `mfa`. **Don't go on without it:** a policy of the university lets create without the second factor, and refuses to delete.

**2. The bootstrap,** to see that nothing has changed:

```sh
terraform/bootstrap.sh
```

**3. The net:** a timer of this computer that destroys the cluster at a fixed time, in case the session is lost. The computer has to stay on, open and plugged in, and without a restart.

```sh
export ARM_SUBSCRIPTION_ID=$(az account show --query id -o tsv)
terraform -chdir=terraform/cluster init -backend-config=../state.tfbackend
systemd-run --user --unit=boutique-net --on-calendar='2027-01-09 18:30' --setenv=PATH --setenv=ARM_SUBSCRIPTION_ID \
  terraform -chdir="$PWD/terraform/cluster" destroy -auto-approve
systemctl --user list-timers boutique-net.timer      # when it goes off
```

**4. Create it.** In the page of the run, approve `plan` and read what it would create: 6 to add, 0 to change, 0 to destroy, with one `Standard_E2ds_v4` and two `Standard_D2ds_v4`. Only then, approve `create`: **from that moment, 0.40 € an hour.** The cluster takes ~7 min, and what Argo CD brings, ~6 more.

```sh
gh workflow run infra.yaml -f do=create -f revision=main      # in the campaign, its tag
```

**5. Get in,** without leaving `kubectl` on it, so that nothing done by hand goes to the wrong cluster:

```sh
eval "$(terraform -chdir=terraform/cluster output -raw credentials)"
kubectl config use-context kind-boutique
kubectl --context boutique-aks get applications -n argocd      # everything but the scenarios, Synced and Healthy
```

**6. What the session is for.** A round of the campaign, from [`campaign/README.md`](../campaign/README.md#from-github). And the CD, with [production](../argocd/README.md#production), which has to go before anything is measured:

```sh
kubectl --context boutique-aks patch application scenarios -n argocd --type=merge -p '{"spec":{"source":{"helm":{"valuesObject":{"production":true}}}}}'
gh workflow run staging.yaml      # B with the images of the pull request of the digests, its tests, and nothing
```

Meanwhile the shop is in <https://boutique-tfm.spaincentral.cloudapp.azure.com>. If the staging passed, merging the pull request takes the images to production within 3 min. At the end, the first command again, with `false`.

**7. Destroy it, and look that nothing is left.** `Destroy complete!` speaks only of what is in the state:

```sh
gh workflow run infra.yaml -f do=destroy
az resource list --query "[].{name:name, type:type, group:resourceGroup}" -o table
systemctl --user stop boutique-net.timer
az logout
```

There have to be three things: the storage and the identity, in `boutique-state`, and the `NetworkWatcher` that Azure makes by itself, which is free. The cost arrives the next day, in the portal.

## If something goes wrong

| What | What to do |
|---|---|
| GitHub can't create or destroy it | The same from this computer, after steps 1 and 3: `terraform -chdir=terraform/cluster apply`, which shows the plan and asks. For Argo CD, `terraform -chdir=terraform/argocd init -backend-config=../state.tfbackend`, and `apply -var revision=main` |
| It stops halfway | What it made is in the state, and costs. The same run again goes on from there |
| There are no machines free (`AllocationFailed`, `SkuNotAvailable`) | From this computer, with `-var zone=2`, and then `-var location=belgiumcentral` |
| The state is locked | If nobody is at it: `terraform -chdir=terraform/cluster force-unlock <the number that it says>` |
| It leaves an `errored.tfstate` | **Don't delete it:** it is the only one that knows what was created. `terraform state push errored.tfstate` |
| `destroy` is refused (`RequestDisallowedByPolicy`) | The pass didn't have the second factor: `az logout`, and step 1 |
| This computer is lost with the cluster on | From any device, the portal: the cluster `boutique`, *Delete* |
