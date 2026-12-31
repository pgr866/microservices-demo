# The Azure of the experiment

*[Español](README.es.md)*

Everything that is created in Azure, as code, and how a session goes from beginning to end.

| | What it is | Lives | Costs |
|---|---|---|---|
| [`bootstrap.sh`](bootstrap.sh) | What Terraform needs to begin: the storage of its state, the identity of GitHub, and who may do what | Always | Cents a month |
| [`budget/`](budget) | An email at 50 and at 80 % of the credit | Always | Nothing |
| [`cluster/`](cluster) | The network, the cluster and its three machines. What this account can't have is in [`limits.tf`](cluster/limits.tf) | One session | **0.40 € an hour** |
| [`argocd/`](argocd) | Argo CD, with the three files of [`argocd/`](../argocd/README.md). It brings the rest from git | As long as the cluster | Nothing |

## How it works

- **IaC** (*Infrastructure as Code*): the infrastructure described in files in git, which a tool creates, changes and destroys.
- **Terraform** is that tool. **`plan`** works out what would change by comparing the code with what exists, **`apply`** does it and **`destroy`** deletes everything of the folder.
- **State:** the file where it writes down what it created. Without it, it would want to create everything again while what exists goes on costing. It is kept in a storage account of Azure, with a lock, versions and 30 days to get back what was deleted.
- **A folder, with its own state, for each thing that is born and dies together,** because `destroy` deletes everything in its own ([ADR 0018](../docs/adr/0018-terraform-by-what-lives-together.md)). If the spending alert were with the cluster, the first `destroy` would take it away.
- **AKS** (*Azure Kubernetes Service*): managed Kubernetes. Microsoft runs the control plane, free and out of our reach, and the machines are paid for.

## What Azure doesn't allow, and what it decided

The account is **Azure for Students**. Its limits can't be raised without moving to pay-as-you-go, and that would take away the only thing that really stops the spending: once the credit is over, Azure turns everything off and charges nothing. Several decisions of the project come from these limits.

| The limit | What it decided |
|---|---|
| **$91 of credit** (about 83 €), which expire on 12 November 2027 | 90 % of the work is in kind, free. In Azure nothing is developed, it is checked. The cluster lasts one session: left on it would be ~290 € a month, all the credit in nine days |
| **The spending shows 8-24 h late** | The alert of [`budget/`](budget) is no brake during a session. The safety net is a timer that destroys the cluster at a fixed time |
| **6 CPUs per region** | Three machines of 2 CPUs, and not the four that were planned ([ADR 0017](../docs/adr/0017-three-machines-in-aks.md)). Two for the shop, so that each replica of C and D has its own, and **one for everything else**: k6, Prometheus, Argo CD, Istio and Kyverno share it. It is a limitation of the experiment |
| | Only the scenario being measured is deployed |
| | No autoscaling of machines and no upgrade of the cluster: both ask for one more. It isn't upgraded, it is created again |
| **4 CPUs per family of machines** | They can't be three alike: two `D2ds_v4` (8 GB) for the shop, and one `E2ds_v4` (16 GB) for the tools, which need more memory |
| **Only five regions, and only two with those machines** | Spain Central, with Belgium Central in reserve (8 % more expensive) |
| **The machines that it offers** | Neither the v5, which are in the list with a limit of 0, nor the B series, which saves up CPU when it rests and spends it later: the same load wouldn't cost the same twice |
| **Of each 2 CPUs 1,900m are left, and Azure puts its pods there** | Each tool reserves what it was measured to use. Out with the disk drivers (70m per machine) and *workload identity* (200m), which nobody uses. The CI adds up [whether it fits](#what-fits) |
| **It keeps 20 MB of memory for each pod that the machine could have** | `max_pods` written down: 50 on those of the shop and 60 on the other. With the default 250, it would keep a quarter of the memory |
| **50 GB of disk in the cache of the machine** | The system goes there, faster and without paying for a separate disk |
| **3 public addresses** | 2 are used: the way out of the cluster and the entrance of production |
| **Deleting requires having signed in with two-factor authentication,** and creating doesn't (it is a policy of the university) | Before creating anything it is checked that the pass has it. If not, one could create and not delete |
| **The directory is that of the university,** and doesn't let groups be created | The permissions are given to people and to the identity of GitHub, over the resource groups |
| **The control plane can't be seen** | They are two copies of the API server, and their counters jump from one to the other: what the admission takes is measured in Kyverno and istiod (fault 59) |
| **Cilium is Microsoft's,** and can't be configured | kind is set up like theirs, and not the other way round. Without Hubble, which there is paid for. The circuit breaker comes from Istio |
| **Nothing ensures that there are machines free** | The zone and the region are changed with a variable |

What the account doesn't allow is refused in the plan ([`limits.tf`](cluster/limits.tf)), and not after 10 minutes of creating the cluster.

**See it in Azure,** after `az login`. They only read, and cost nothing:

```sh
az vm list-usage --location spaincentral -o table                                # the CPUs per region and per family: used and limit
az vm list-skus --location spaincentral --size Standard_D2 --all -o table        # which machines it offers; Restrictions says which it doesn't
az network list-usages --location spaincentral -o table                          # the public addresses
az aks get-versions --location spaincentral -o table                             # the versions of Kubernetes
az policy assignment list --query "[].displayName" -o tsv                        # the policies of the university
```

The credit and the spending, in the [portal](https://portal.azure.com): *Cost Management* → *Cost analysis*, by resource.

### What fits

What the pods reserve on the fullest machine of the shop, with scenario D and the noisy neighbor, of the **1,900m** that it gives:

| | CPU |
|---|---|
| The pods of Azure (Cilium, the network and what connects it with the control plane) | 300m |
| Our two agents (Istio and Chaos Mesh) | 20m |
| A pod of each of the ten services, with its proxy | 1,310m |
| The noisy neighbor | 200m |
| **Total** | **1,830m: 70 are left** |

- **The CI adds it up in each pull request** ([`ci/check.sh`](../ci/check.sh)): if something no longer fits, it isn't merged.
- **Azure changes its own without a word:** 240m in session 1 and 300m in session 2. It is the first thing to look at in each session.
- **On the machine of the tools** ~210m are left with the load and the witness.
- **Production** reserves 2,690m of the 3,160m free between the two. That is why `frontend` only gets to 3 pods there, and in the staging each app reserves 10m.

## The cluster

- **The three machines, in the same zone:** between two buildings each call takes a little longer, and which pod lands where would change with each deployment.
- **The `app` pool has a taint,** as in kind. The `carga` pool doesn't, so that whatever chooses none lands there.
- **Nothing changes by itself between sessions:** Kubernetes 1.36.4, the same patch as kind, and without automatic upgrades, not even the weekly ones of the system of the machines, which Azure turns on by default.
- **Without the administrator account of AKS,** which couldn't be revoked. You get in with **Entra ID** (the directory of accounts of Azure), and what each one may do inside is a permission of Azure.
- **Without a registry of images in Azure:** AKS downloads the same ones as kind, from that of GitHub ([ADR 0027](../docs/adr/0027-aks-reads-the-registry-of-github.md)).

## GitHub gets in without a password

- **OIDC** (*OpenID Connect*): GitHub signs a paper that says which job it is, and Azure exchanges it for a temporary token. No password is kept anywhere.
- **The `azure` environment of GitHub** requires the approval of the author and only admits `main`. Azure checks the signature, and that the paper says exactly this repository and that environment.
- **Two doors with two guards:** GitHub decides who gets the paper, and Azure whom it believes. **Azure sees neither the branch nor the approval:** if someone took those rules away in GitHub, it would go on opening. `bootstrap.sh` sets them.
- **Least privileges:** four, all inside its groups: the state, creating and destroying the cluster, administering it inside, and giving a single permission, that of the cluster over its network.

[`infra.yaml`](../.github/workflows/infra.yaml) creates and destroys the cluster and Argo CD this way, by hand. **Creating asks for two approvals,** to read the plan before approving what costs; destroying, for one.

## Without spending anything

```sh
ci/run.sh                                                    # the format, and whether the code is valid; without an account
gh workflow run infra.yaml -R pgr866/microservices-demo      # the plan: what it would create, against the real Azure
```

## A session

The first one, on 5 December 2026, had the machines on for 56 minutes, ~0.52 € ([how it went](../docs/notes/azure-session.md#the-first-session)). The second, on 29 December 2026, was the first one that GitHub created and destroyed: 4 h 11 min of machines, ~1.70 € ([how it went](../docs/notes/azure-session.md#the-second-session)).

**1. Sign in,** with the account of the university and its second factor:

```sh
az login
az account get-access-token --query accessToken -o tsv | cut -d. -f2 | tr '_-' '/+' | base64 -d 2>/dev/null | grep -o '"amr":[^]]*]'
```

The browser opens by itself. Not with `--use-device-code`: since December 2026 the university lets nobody in with a code («You don't have access to this»). The second line has to say `mfa`. **Don't go on without it:** a policy of the university lets you create without the second factor, and refuses to delete.

**2. The bootstrap,** to see that nothing has changed:

```sh
terraform/bootstrap.sh
```

**3. The safety net:** a timer of this computer that destroys the cluster at a fixed time, in case the session is lost. The computer has to stay on, open and plugged in, and without a restart.

```sh
export ARM_SUBSCRIPTION_ID=$(az account show --query id -o tsv)
terraform -chdir=terraform/cluster init -backend-config=../state.tfbackend
systemd-run --user --unit=boutique-net --on-calendar='2027-01-09 18:30' --setenv=PATH --setenv=ARM_SUBSCRIPTION_ID \
  terraform -chdir="$PWD/terraform/cluster" destroy -auto-approve
systemctl --user list-timers boutique-net.timer      # when it goes off
```

**4. Create it.** In the [page of the run](https://github.com/pgr866/microservices-demo/actions/workflows/infra.yaml), approve `plan` and read what it would create: 6 to add, 0 to change, 0 to destroy, with one `Standard_E2ds_v4` and two `Standard_D2ds_v4`. Only then, approve `create`: **from that moment, 0.40 € an hour.** The cluster takes ~7 min, and what Argo CD brings, ~6 more.

```sh
gh workflow run infra.yaml -R pgr866/microservices-demo -f do=create -f revision=main      # in the campaign, its tag
```

**5. Get into the cluster,** without leaving `kubectl` pointing at it, so that nothing done by hand goes to the wrong cluster:

```sh
eval "$(terraform -chdir=terraform/cluster output -raw credentials)"
kubectl config use-context kind-boutique
kubectl --context boutique-aks get applications -n argocd      # everything but the scenarios, Synced and Healthy
kubectl --context boutique-aks describe nodes | grep -A6 'Allocated resources'      # how much is reserved on each machine
```

Every command of the other READMEs works here with `--context boutique-aks`, also those of the web pages: `kubectl --context boutique-aks port-forward …`. The scripts (`scenario.py`, `k6/run.sh`, `campaign.py`) use the cluster that `kubectl` points at: to launch them against AKS, `kubectl config use-context boutique-aks`, and at the end, back to `kind-boutique`.

**6. What the session is for.** A round of the campaign, from [`campaign/README.md`](../campaign/README.md#from-github). And the CD, with [production](../argocd/README.md#production), which has to go before anything is measured:

```sh
kubectl --context boutique-aks patch application scenarios -n argocd --type=merge -p '{"spec":{"source":{"helm":{"valuesObject":{"production":true}}}}}'
gh workflow run staging.yaml -R pgr866/microservices-demo      # B with the images of the pull request of the digests, its tests, and nothing
```

Meanwhile the shop is at <https://boutique-tfm.spaincentral.cloudapp.azure.com>. If the staging passed, merging the pull request takes the images to production in less than 3 min. At the end, the first command again, with `false`.

**7. Destroy it, and look that nothing is left.** `Destroy complete!` speaks only of what is in the state:

```sh
gh workflow run infra.yaml -R pgr866/microservices-demo -f do=destroy
az resource list --query "[].{name:name, type:type, group:resourceGroup}" -o table
systemctl --user stop boutique-net.timer
az logout
```

There have to be three things: the storage and the identity, in `boutique-state`, and the `NetworkWatcher` that Azure creates by itself, which is free. The cost arrives the next day, in the portal.

## If something goes wrong

| What | What to do |
|---|---|
| GitHub can't create or destroy it | The same from this computer, after steps 1 and 3: `terraform -chdir=terraform/cluster apply`, which shows the plan and asks. For Argo CD, `terraform -chdir=terraform/argocd init -backend-config=../state.tfbackend`, and `apply -var revision=main` |
| It stops halfway | What it created is in the state, and costs. The same run again goes on from there |
| There are no machines free (`AllocationFailed`, `SkuNotAvailable`) | From this computer, with `-var zone=2`, and then with `-var location=belgiumcentral` |
| The state is locked | If nobody is at it: `terraform -chdir=terraform/cluster force-unlock <the number that it says>` |
| It leaves an `errored.tfstate` | **Don't delete it:** it is the only one that knows what was created. `terraform state push errored.tfstate` |
| `destroy` is refused (`RequestDisallowedByPolicy`) | The pass didn't have the second factor: `az logout`, and step 1 |
| This computer is lost with the cluster on | From any device, the portal: the cluster `boutique`, *Delete* |

Why it is like this, and where it fails without a word, in the [note](../docs/notes/terraform.md).
