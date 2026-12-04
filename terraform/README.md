# The Azure of the experiment

Everything that is created in Azure, as code: the network, the cluster of AKS with its three machines, the registry of images, the warning of what is spent, and Argo CD, which brings the rest from git. How it is designed, what can be known of it without an account and where it fails without a word: [the note](../docs/notas/terraform.md). Why three machines, and why these folders: ADR [0017](../docs/adr/0017-three-machines-in-aks.md) and [0018](../docs/adr/0018-terraform-by-what-lives-together.md).

**What there is in Azure, since 4 December 2026:** the bootstrap and the warning of what is spent, which are for cents a month. Neither the registry nor the cluster has been created: both have been planned against the account, with 1 and 7 resources to add, and the part of Argo CD has been applied and destroyed on kind.

| | What it is | Lives | Costs |
|---|---|---|---|
| [`bootstrap.sh`](bootstrap.sh) | What Terraform needs to begin: the services turned on, the storage of its state, the identity of GitHub, two empty groups, and who may do what in each | Always | Cents a month |
| [`budget/`](budget) | An email at 50 and at 80 % of the credit | Always | Nothing |
| [`registry/`](registry) | The registry of images | From the session that needs it | 0.15 € a day |
| [`cluster/`](cluster) | The network, the cluster and its machines. What this subscription can't have is in [`limits.tf`](cluster/limits.tf) | One session | 0.40 € an hour |
| [`argocd/`](argocd) | Argo CD, with the three files of [`argocd/`](../argocd/README.md), by [`modules/argocd`](modules/argocd) | As long as the cluster | Nothing |
| [`push-images.sh`](push-images.sh) | The ten images of the shop, from this computer to the registry, and the component that has AKS use them | | |
| [`kind/`](kind) | The same Argo CD on a small cluster of kind, to try it for real | Minutes | Nothing |

What changes in the tools when they are in AKS is in [`aks/`](../aks), over the values of [`kind/`](../kind): Argo CD takes it when it is told that the cluster is that one.

## Without an account

```sh
docker build --tag ci ci
docker run --rm --volume "$PWD:/repo:ro" ci terraform bootstrap capacity scanner identifiers
```

The same that the CI runs ([`ci/README.md`](../ci/README.md)). With Terraform 1.17 on this computer, in one folder:

```sh
terraform -chdir=terraform/cluster init -backend=false
terraform -chdir=terraform/cluster test
```

**A resource that comes or goes** has to be in [`ci/terraform.toml`](../ci/terraform.toml), in the list of its folder: the question that it makes one answer is whether it has to disappear at the end of a session. A new version of a provider goes in the `versions.tf` of each folder, and then `terraform init -upgrade`, which writes its fingerprint in `.terraform.lock.hcl`.

## Argo CD on kind

It needs ~2.5 GB free, with the other cluster at rest. Argo CD only sees what is on GitHub: `revision` is a branch that is there.

```sh
kind create cluster --config terraform/kind/cluster.yaml && kubectl config use-context kind-boutique
terraform -chdir=terraform/kind init
terraform -chdir=terraform/kind apply -var revision=main
kubectl --context kind-terraform get applications -n argocd        # each one Synced and Healthy, in ~4 min
terraform -chdir=terraform/kind apply -var revision=main           # nothing to change
terraform -chdir=terraform/kind destroy -var revision=main         # ~50 s
kind delete cluster --name terraform && rm terraform/kind/terraform.tfstate*
```

Its node offers the CPU that the third machine of AKS leaves for what is ours ([`cluster.yaml`](kind/cluster.yaml)), so it also says whether it fits. With `-var aks=false`, it doesn't. The applications of the scenarios stay `Unknown`: they ask for the images of the registry, which aren't there.

`terraform apply` ends when Argo CD is up, and what it deploys isn't yet, nor may ever be. It isn't Terraform that says whether it is fine, but the applications.

## The first session

An hour or two, and ~1.20 €. It creates everything, checks it and destroys it. **You** are the author, the only one who can enter Azure: a page in the browser, with the second factor. Everything else are commands that Claude or anybody runs, and the three that create or destroy stop to ask.

### Before that day, for free

On this computer, `az` (the command line of Azure) and `kubelogin` (which turns who is in Azure into who is in the cluster). Microsoft has no package for Debian 13, and the one for 12 works, tried in a clean one:

```sh
curl -sLS https://packages.microsoft.com/keys/microsoft.asc | sudo gpg --dearmor -o /etc/apt/keyrings/microsoft.gpg
echo "deb [arch=amd64 signed-by=/etc/apt/keyrings/microsoft.gpg] https://packages.microsoft.com/repos/azure-cli/ bookworm main" | sudo tee /etc/apt/sources.list.d/azure-cli.list
sudo apt-get update && sudo apt-get install -y azure-cli
az aks install-cli --install-location /tmp/kubectl --kubelogin-install-location ~/.local/bin/kubelogin
```

### 1. Enter, with the second factor

```sh
az login --use-device-code
az account get-access-token --query accessToken -o tsv | cut -d. -f2 | tr '_-' '/+' | base64 -d 2>/dev/null | grep -o '"amr":\[[^]]*\]'
```

**You:** open the page that it says, type the code, and enter with the account of the university and its second factor. Choose the subscription if it asks.

The second command has to say `mfa`. **Don't go on without it:** a policy of the university lets create without the second factor, and refuses to delete. The cluster would be there, costing, and `destroy` would be denied.

### 2. The bootstrap

```sh
terraform/bootstrap.sh
export ARM_SUBSCRIPTION_ID=$(az account show --query id -o tsv)
```

**Done on 4 December 2026:** 8 min, almost all of it waiting for the services to be turned on, and nothing to create when it was repeated, in one. That day it is run again, to see that nothing has changed, and it leaves `state.tfbackend` on a computer that doesn't have it. At the end it says what this account may have, and it has to be the same as then: 6 CPUs, 4 of each of the two families, and **3 public addresses**, of which the cluster takes one and the entry from outside will take another. And the two machines, each with a `1` among its zones and a cache of 53687091200 bytes, the 50 GB that their system takes: with another zone, `-var zone` in step 4; with less cache, [`cluster/limits.tf`](cluster/limits.tf).

A permission that has just been given takes up to 10 min to count. A `403` in the next step is that: wait and repeat it.

### 3. The warning, the registry and the images

```sh
terraform -chdir=terraform/budget init -backend-config=../state.tfbackend
terraform -chdir=terraform/budget apply              # nothing to change: it is there since 4 December 2026
terraform -chdir=terraform/registry init -backend-config=../state.tfbackend
terraform -chdir=terraform/registry apply
az acr login --name "$(terraform -chdir=terraform/registry output -raw name)"
git switch -c session/1
terraform/push-images.sh "$(terraform -chdir=terraform/registry output -raw login_server)"
git add kustomize/components/images-acr && git commit -m "The images of the first session" && git push -u origin session/1
```

**You:** the registry says that it will create one resource; answer `yes`. From here on, 0.15 € a day.

The images come from this computer because there is no CD yet. Those of the tools come from where they do in kind. `session/1` is never merged: `main` gets its images from the CD (Task 10).

### 4. The cluster

```sh
terraform -chdir=terraform/cluster init -backend-config=../state.tfbackend
terraform -chdir=terraform/cluster apply
eval "$(terraform -chdir=terraform/cluster output -raw credentials)"
kubectl --context boutique-aks get nodes -L pool
```

**You:** the plan has to say **7 to add, 0 to change, 0 to destroy**; then `yes`. About 10 min. **From here on, 0.40 € an hour,** also if it fails halfway.

Three nodes, two of `app` and one of `carga`. If there are no machines free (`AllocationFailed`, `SkuNotAvailable`, `OverconstrainedZonalAllocationRequest`), the same with `-var zone=2`, and then with `-var location=belgiumcentral`, for the registry too.

### 5. Argo CD

```sh
terraform -chdir=terraform/argocd init -backend-config=../state.tfbackend
terraform -chdir=terraform/argocd apply -var revision=session/1
kubectl config use-context boutique-aks              # the scripts of the experiment use the one that is on
kubectl get applications -n argocd -w
```

**You:** `yes` to 5 to add. In ~5 min, `tools`, `scenarios` and the nine that they hold have to be `Synced` and `Healthy`; the six of the scenarios, `OutOfSync` and `Missing`, until one is asked for.

### 6. The checks

The script of the next branch: [what it needs](#what-the-script-of-the-checks-needs).

### 7. Destroy it

```sh
terraform -chdir=terraform/argocd destroy -var revision=session/1      # if it takes more than 5 min, Ctrl+C and go on
terraform -chdir=terraform/cluster destroy
terraform -chdir=terraform/registry destroy
git push origin --delete session/1; git switch main; git branch -D session/1
kubectl config use-context kind-boutique; kubectl config delete-context boutique-aks
```

**You:** say yes to each one. What it deletes has to be what it created: 5, 7 and 1.

**And look that nothing is left.** `Destroy complete!` speaks of what is in the state, and of nothing else:

```sh
for group in boutique-cluster boutique-registry; do az resource list --resource-group $group --query "[].type" -o tsv; done      # nothing
az group exists --name boutique-nodes                                                                                             # false
az resource list --query "[].{type: type, group: resourceGroup}" -o table                                                         # only those of boutique-state
az logout
```

**You:** the next day, look at the cost in the portal (Cost Management, by resource). It arrives 8 to 24 hours late.

### If something goes wrong

| What | What to do |
|---|---|
| `apply` fails halfway | What was created is in the state, and costs. Repeat it: it goes on from there. Or `destroy` |
| `destroy` fails or is cut | The same: repeat it until it says 0 |
| It says that the state is locked | Somebody else is at it, or it was cut. If nobody is: `terraform force-unlock <the number that it says>` |
| It can't write the state, and leaves `errored.tfstate` | **Don't delete it:** it is the only one that knows what was created. `terraform state push errored.tfstate` |
| The state is lost | The version before: in the portal, `boutique-state`, the container `tfstate`. Otherwise, delete by hand what there is in `boutique-cluster`; `boutique-nodes` goes with the cluster |
| `destroy` is refused (`RequestDisallowedByPolicy`) | The session didn't have the second factor: `az logout`, and step 1 again |
| Argo CD doesn't go | `destroy` the cluster, which takes it. In the next session, `apply` sees that it isn't there and installs it |

## What the script of the checks needs

It comes in the next branch, rehearsed in kind. From this one, it has:

- **The names:** the context `boutique-aks`; the groups `boutique-cluster`, `boutique-registry`, `boutique-state` and `boutique-nodes` (the one that Azure makes); the labels `pool=app` and `pool=carga`.
- **What has to be true of what Azure decides,** which no plan says: the version of Kubernetes and that of Cilium (ADR 0001); the image of the system of the machines, to write it down, since it can't be fixed; that `kubectl describe node` gives out what [`ci/capacity.toml`](../ci/capacity.toml) says, and that Azure's pods reserve that; how much of the 50 GB of the system is free with every image in; and that nothing is `Pending`.
- **What was already asked of it** in AGENTS.md (Task 7): the metrics of Cilium, the circuit breaker, the DNS, the probes with a NetworkPolicy, the agent of Chaos Mesh and the neighbor of E3.
- **That AKS doesn't fight with Argo CD:** it changes by itself the programs that look at each pod, and everything has to stay `Synced`, a quarter of an hour later too.
- **The images of the session:** `campaign/campaign.py` takes those of the overlays, as they are in kind, to see whether they are in each node. In AKS it has to take them with the component.
- **That nothing is left at the end,** with the commands of step 7: it is the only check that costs money if it fails.
