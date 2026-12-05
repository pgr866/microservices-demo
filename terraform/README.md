# The Azure of the experiment

Everything that is created in Azure, as code: the network, the cluster of AKS with its three machines, the registry of images, the warning of what is spent, and Argo CD, which brings the rest from git. How it is designed, what can be known of it without an account and where it fails without a word: [the note](../docs/notas/terraform.md). Why three machines, and why these folders: ADR [0017](../docs/adr/0017-three-machines-in-aks.md) and [0018](../docs/adr/0018-terraform-by-what-lives-together.md).

**What there is in Azure, since 4 December 2026:** the bootstrap and the warning of what is spent, which are for cents a month. The registry, the cluster and Argo CD were created and destroyed in the first session, on 5 December 2026: 56 minutes of machines, ~0.52 € ([how it went](../docs/notas/azure-session.md#the-first-session)).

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

## From GitHub

A job that the author asks for and approves gets into Azure without any password, plans [`cluster/`](cluster) with the real state, and creates nothing: `gh workflow run infra.yaml --ref main` ([what it asks, and what each answer means](../azure/README.md#from-github)). It has said yes to everything since 5 December 2026. That its permissions are enough to create and to destroy isn't known yet: the first session is from this computer.

## The first session

Two hours at most, and ~0.60 €. It creates everything, asks it what has to be known and destroys it. **You** are the author, the only one who can enter Azure: a page in the browser, with the second factor. Everything else are commands that anybody runs, and those that create or destroy stop to ask.

| | How long | With the machines on |
|---|---|---|
| 1 to 3. Enter, the bootstrap, the registry and the images | ~12 min, with the images in the cache of this computer | No |
| 4. The cluster | 7 min | Yes, from the first minute |
| 5. Argo CD | 1 min; what it brings takes 6 more, while the questions begin | Yes |
| 6. The questions | 35 min, alone | Yes |
| 7. Destroy it, and look that nothing is left | 8 min | Until the cluster is gone |

As it was on 5 December 2026. **Nobody has to type «yes»** ([ADR 0021](../docs/adr/0021-a-session-with-the-clock-on.md)): each plan can go to a file outside the repository (`plan -out`), be compared with [`ci/terraform.toml`](../ci/terraform.toml) or with the state, and that file is applied (`apply <file>`), which doesn't ask; the file has the identifiers of the account, and is deleted at the end. That day, a timer of this computer would have destroyed everything at two hours, had the session been lost.

**When to stop.** The machines on for two hours (~0.80 €) is the limit, whatever is left to ask. Before that, if the questions say that something has to be done again, and say it twice: the way out is prepared at home. Nothing is investigated with the cluster on but what one command says.

### Before that day, for free

**`main` as it will be used,** with its CI in green; kind at rest, or stopped; and nobody else with the state: `gh workflow run infra.yaml --ref main`, which the author approves, has to say **7 yes**. It also says that the plan is still that of 7 things, and that nothing is on.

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

**You:** open the page, type the code, which lasts 15 min, and enter with the account of the university and its second factor. If the page that it says takes you to personal accounts, the same code in <https://login.microsoftonline.com/common/oauth2/deviceauth>. It asks whether you are entering in Azure CLI: *Continue*, since the other button refuses it. A warning about another directory doesn't matter. Choose the subscription if it asks.

The second command has to say `mfa`, and so does the same with `--resource https://storage.azure.com/`, a pass asked for again, which is what Terraform uses for the state and what destroying will use. **Don't go on without it:** a policy of the university lets create without the second factor, and refuses to delete. The cluster would be there, costing, and `destroy` would be denied. A warning that another directory of the university asks to enrol in the second factor doesn't matter.

With `az`, the option `-o` goes after the command: before it, `az` doesn't know the command, and may install by itself an extension in preview that takes the place of those of AKS (`az extension remove --name aks-preview`).

### 2. The bootstrap

```sh
terraform/bootstrap.sh
export ARM_SUBSCRIPTION_ID=$(az account show --query id -o tsv)
```

**Done on 4 December 2026,** and again on the 5th, with the name of the storage as one more secret for GitHub: 8 min, almost all of it waiting for the services to be turned on, and nothing to create when it was repeated, in one. That day it is run again, to see that nothing has changed, and it leaves `state.tfbackend` on a computer that doesn't have it. At the end it says what this account may have, and it has to be the same as then: 6 CPUs, 4 of each of the two families, and **3 public addresses**, of which the cluster takes one and the entry from outside will take another. And the two machines, each with a `1` among its zones and a cache of 53687091200 bytes, the 50 GB that their system takes: with another zone, `-var zone` in step 4; with less cache, [`cluster/limits.tf`](cluster/limits.tf).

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
docker logout "$(terraform -chdir=terraform/registry output -raw login_server)"   # az logout doesn't take this pass away
git add kustomize/components/images-acr && git commit -m "The images of the first session" && git push -u origin session/1
```

**You:** the registry says that it will create one resource; answer `yes`. From here on, 0.15 € a day.

The images come from this computer because there is no CD yet. Those of the tools come from where they do in kind. `session/1` is never merged: `main` gets its images from the CD (Task 10).

### 4. The cluster

```sh
terraform -chdir=terraform/cluster init -backend-config=../state.tfbackend
terraform -chdir=terraform/cluster apply
eval "$(terraform -chdir=terraform/cluster output -raw credentials)"
kubectl config use-context kind-boutique             # az has just left kubectl on the new one
kubectl --context boutique-aks get nodes -L pool
```

**You:** the plan has to say **7 to add, 0 to change, 0 to destroy**; then `yes`. About 10 min. **From here on, 0.40 € an hour,** also if it fails halfway.

Three nodes, two of `app` and one of `carga`. If there are no machines free (`AllocationFailed`, `SkuNotAvailable`, `OverconstrainedZonalAllocationRequest`), the same with `-var zone=2`, and then with `-var location=belgiumcentral`, for the registry too.

### 5. Argo CD

```sh
terraform -chdir=terraform/argocd init -backend-config=../state.tfbackend
terraform -chdir=terraform/argocd apply -var revision=session/1
```

**You:** `yes` to 5 to add. What it brings takes ~5 min more, and nobody has to wait for it: the next step does, while the machines download the images.

`kubectl` stays on kind, so that nothing done by hand goes to the wrong cluster. To look at this one, `--context boutique-aks`.

### 6. The questions

```sh
python3 azure/check.py aks
```

The checkout has to be on `session/1`, pushed. It asks 25 questions in ~30 min, without anybody, and writes the answers in `azure/answers/`. What each one is, and what each answer means: [`azure/README.md`](../azure/README.md). At the end it says what to do, and what the machines have cost so far.

| What it says at the end | What to do |
|---|---|
| Everything has been answered | Step 7, now |
| To be put right | If it is a push to `session/1`, that; 3 min, and only those questions again: `python3 azure/check.py aks <question>...`. One try each |
| Something has to be done again | Only that question, once more. If it says the same, step 7 |
| Nobody knows | What stopped it comes first. A question that nobody has answered isn't a yes |

**In the first two minutes** it says whether the cluster is the one that was asked for, and what it is like. If that is a «no», Ctrl+C and step 7: the rest isn't going to be worth its time. Ctrl+C leaves nothing of the questions in the cluster.

### 7. Destroy it

```sh
terraform -chdir=terraform/argocd destroy -var revision=session/1      # if it takes more than 5 min, Ctrl+C and go on
terraform -chdir=terraform/cluster destroy
terraform -chdir=terraform/registry destroy
```

**You:** say yes to each one. What it deletes has to be what it created: 5, 7 and 1.

**And look that nothing is left.** `Destroy complete!` speaks of what is in the state, and of nothing else. This one asks Azure:

```sh
python3 azure/left.py          # «Nothing is left»: the session is over
```

If something is, it says what, what it costs and how to delete it, and it is asked again. `NOBODY KNOWS` isn't a yes. Only then, the rest:

```sh
kubectl config delete-context boutique-aks; kubectl config delete-user clusterUser_boutique-cluster_boutique; kubectl config delete-cluster boutique
rm -rf ~/.kube/cache/kubelogin
az logout && az account clear
git push origin --delete session/1; git switch main; git branch -D session/1
```

`az logout` leaves behind the cluster and its user in the file of `kubectl`, and the pass of `kubelogin`.

The answers, in `azure/answers/`, aren't in any commit yet, and stay when the branch changes: they go into `main` with the next branch.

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
| This computer is lost with the cluster on | From any device, the portal: the cluster `boutique`, *Delete*; then the registry. Terraform sees it the next time |
