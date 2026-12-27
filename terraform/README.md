# The Azure of the experiment

Everything that is created in Azure, as code: the network, the cluster of AKS with its three machines, the warning of what is spent, and Argo CD, which brings the rest from git. How it is designed, what can be known of it without an account and where it fails without a word: [the note](../docs/notas/terraform.md). Why three machines, and why these folders: ADR [0017](../docs/adr/0017-three-machines-in-aks.md) and [0018](../docs/adr/0018-terraform-by-what-lives-together.md).

**What there is in Azure, since 4 December 2026:** the bootstrap and the warning of what is spent, which are for cents a month. The registry, the cluster and Argo CD were created and destroyed in the first session, on 5 December 2026: 56 minutes of machines, ~0.52 € ([how it went](../docs/notas/azure-session.md#the-first-session)). **There is no registry of Azure any more:** AKS runs the images of the registry of GitHub, as kind ([ADR 0027](../docs/adr/0027-aks-reads-the-registry-of-github.md)).

| | What it is | Lives | Costs |
|---|---|---|---|
| [`bootstrap.sh`](bootstrap.sh) | What Terraform needs to begin: the services turned on, the storage of its state, the identity of GitHub, the empty group of the cluster, and who may do what | Always | Cents a month |
| [`budget/`](budget) | An email at 50 and at 80 % of the credit | Always | Nothing |
| [`cluster/`](cluster) | The network, the cluster and its machines. What this subscription can't have is in [`limits.tf`](cluster/limits.tf) | One session | 0.40 € an hour |
| [`argocd/`](argocd) | Argo CD, with the three files of [`argocd/`](../argocd/README.md), by [`modules/argocd`](modules/argocd) | As long as the cluster | Nothing |
| [`session.py`](session.py) | Each step that creates or destroys: the plan to a file outside the repository, compared with [`ci/terraform.toml`](../ci/terraform.toml) or with the state, and that file applied. And the second factor, looked at before each one | | |
| [`net.py`](net.py) | The net: a timer of this computer that, at the time fixed when it was armed, destroys Argo CD and the cluster, and asks Azure whether anything is left | While a session lasts | |
| [`kind/`](kind) | The same Argo CD on a small cluster of kind, to try it for real | Minutes | Nothing |

What changes in the tools when they are in AKS is in [`values/aks/`](../values/aks), over the values of [`values/`](../values): Argo CD takes it when it is told that the cluster is that one.

## Without an account

```sh
ci/run.sh terraform bootstrap capacity scanner identifiers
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

Its node offers the CPU that the third machine of AKS leaves for what is ours ([`cluster.yaml`](kind/cluster.yaml)), so it also says whether it fits. With `-var aks=false`, it doesn't. The applications of the scenarios show `OutOfSync` and `Missing`, as in kind: none is deployed until it is asked for.

`terraform apply` ends when Argo CD is up, and what it deploys isn't yet, nor may ever be. It isn't Terraform that says whether it is fine, but the applications.

## From GitHub

A job that the author asks for and approves gets into Azure without any password, says what its identity may do, and plans [`cluster/`](cluster) with the real state: `gh workflow run infra.yaml --ref main` ([what it asks, and what each answer means](../azure/README.md#from-github)). It has said yes to everything since 5 December 2026.

**Since 17 December 2026 it also creates and destroys** the cluster and Argo CD ([ADR 0031](../docs/adr/0031-the-pipeline-that-creates-and-destroys.md)): `-f do=create` and `-f do=destroy`. To create, two approvals: the job `plan` writes a summary in the page of the run, and the job `create`, approved once it has been read, plans again and applies only if it says the same. Nothing has been created with it yet: the second session does it, with this computer behind, `session.py` and `net.py` (below), in case its identity can't.

## A session

<a id="the-first-session"></a>Up to half a day, as the second will be; the first one, on 5 December 2026, kept two hours free and had the machines on for 56 minutes, ~0.52 € ([how it went](../docs/notas/azure-session.md#the-first-session)). It creates everything, uses it and destroys it. **You** are the author, the only one who can enter Azure from this computer, with the second factor, and the only one who approves the jobs of GitHub. Everything else are commands that anybody runs.

**Nobody types «yes» to Terraform** ([ADR 0021](../docs/adr/0021-a-session-with-the-clock-on.md)). **In the second session the cluster and Argo CD are created and destroyed by GitHub** ([ADR 0031](../docs/adr/0031-the-pipeline-that-creates-and-destroys.md)): the job compares each plan with [`ci/terraform.toml`](../ci/terraform.toml) to create, or with the state to destroy, and applies that plan and no other. **Your yes is to the job that creates,** once you have read the summary of the one that plans. **Behind it, this computer,** as in the first session: [`session.py`](session.py), which does the same from here, if GitHub can't; and **a net,** [`net.py`](net.py), armed before anything is created, which destroys everything at the time that you fix, if the session is lost: a timer of this computer, outside of whatever runs the session.

| | How long, in the first | With the machines on |
|---|---|---|
| 1 to 3. Enter, the bootstrap and the net | ~5 min | No |
| 4. The warning | 1 min | No |
| 5. The cluster and Argo CD, from GitHub | 7 min and 1 in the first, from this computer; what Argo CD brings takes 6 more | Yes, from the first minute |
| 6. The same from this computer, if GitHub can't | | Yes |
| 7. What the session is for | 35 min, the questions | Yes |
| 8. Destroy it, and look that nothing is left | 8 min | Until the cluster is gone |

**When to stop.** The time of the net is the limit, whatever is left to do: two hours in the first, half a day in the second. Before that, if something says that work has to be done again, and says it twice: the way out is prepared at home. Nothing is investigated with the cluster on but what one command says.

### Before that day, for free

**`main` as it will be used,** with its CI in green; kind at rest, or stopped; and nobody else with the state: `gh workflow run infra.yaml --ref main`, which the author approves, has to say **6 yes, and two no that are expected:** `permissions` and `beyond`, both of the group of the old registry of Azure (`boutique-registry`) and a permission of the identity of GitHub in it, which the bootstrap deletes in step 2. After it, 8 yes. It also says that the plan is still that of 6 things, that nothing is on, that its roles let it create and delete each of them, and that Azure gives it a pass for the clusters too, which is what the job that creates and the staging get in with: it did on 17 December 2026. Any other «no» comes first.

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
python3 terraform/session.py enter
```

**You:** open the page, type the code, which lasts 15 min, and enter with the account of the university and its second factor. If the page that it says takes you to personal accounts, the same code in <https://login.microsoftonline.com/common/oauth2/deviceauth>. It asks whether you are entering in Azure CLI: *Continue*, since the other button refuses it. A warning about another directory doesn't matter. Choose the subscription if it asks.

The second command has to say `mfa` twice: in the pass, and in a new one for the state, which is what Terraform uses and what destroying will use. **Don't go on without it:** a policy of the university lets create without the second factor, and refuses to delete. The cluster would be there, costing, and `destroy` would be denied. `session.py` looks at it again before each step that creates or destroys, and says no without it. A warning that another directory of the university asks to enrol in the second factor doesn't matter.

With `az`, the option `-o` goes after the command: before it, `az` doesn't know the command, and may install by itself an extension in preview that takes the place of those of AKS (`az extension remove --name aks-preview`). During a session, `az config set extension.use_dynamic_install=no`.

### 2. The bootstrap

```sh
terraform/bootstrap.sh
export ARM_SUBSCRIPTION_ID=$(az account show --query id -o tsv)
```

**Done on 4 December 2026,** and again on the 5th, with the name of the storage as one more secret for GitHub: 8 min, almost all of it waiting for the services to be turned on, and nothing to create when it was repeated, in one. That day it is run again, to see that nothing has changed, and it leaves `state.tfbackend` on a computer that doesn't have it. **In the second session it also deletes the group of the registry of Azure,** empty, with the permission that the identity of GitHub had there: it says `deleted`, once ([ADR 0027](../docs/adr/0027-aks-reads-the-registry-of-github.md)). From then on, the questions of GitHub say 8 yes. At the end it says what this account may have, and it has to be the same as then: 6 CPUs, 4 of each of the two families, and **3 public addresses**, of which the cluster takes one and the entry from outside will take another. And the two machines, each with a `1` among its zones and a cache of 53687091200 bytes, the 50 GB that their system takes: with another zone, `-var zone` in step 4; with less cache, [`cluster/limits.tf`](cluster/limits.tf).

A permission that has just been given takes up to 10 min to count. A `403` in the next step is that: wait and repeat it.

### 3. The net

```sh
python3 terraform/net.py arm +1m           # tried for real, with nothing to destroy: in a minute it goes off
python3 terraform/net.py look              # once it has, «the net has run: Azure says that nothing is left»
python3 terraform/net.py arm 18:30         # now for the session: at that time everything goes, whatever is left
```

At its time it gets into Azure, asking again each minute if it doesn't answer; destroys Argo CD (5 min at most: the cluster takes it anyway) and then the cluster; and asks Azure whether anything is left. What it does is in `~/.local/state/boutique-net/log`. **If the first one doesn't say that nothing is left, nothing is created:** what it says comes first.

Until it has run, the computer doesn't go to sleep by itself. **Closing the lid sleeps it all the same, and so does the battery running out:** open, and plugged in. After a restart, it goes off at the login if its time has passed. Armed again, it moves: if the session needs more time, decide it before, not with the clock on. `look` says when it goes off, whether the computer is kept awake and whether az still has a pass: once in the middle of the session, to see that it would still get in.

### 4. The warning

```sh
python3 terraform/session.py create budget         # nothing to change: it is there since 4 December 2026
```

The images are already in the registry of GitHub, signed by the CD, and `main` names them by their digest: what the cluster runs is what kind runs ([ADR 0027](../docs/adr/0027-aks-reads-the-registry-of-github.md)). In the first session they went from this computer to a registry of Azure, in a branch of the session.

### 5. The cluster and Argo CD, from GitHub

```sh
gh workflow run infra.yaml -R pgr866/microservices-demo --ref main -f do=create -f revision=main
```

**You:** in the page of the run, approve `plan` (the environment `azure`). In a minute it says its questions and, in its summary, what it would create: it has to say **6 to add, 0 to change, 0 to destroy**, Kubernetes 1.36.4, one `Standard_E2ds_v4` (carga) and two `Standard_D2ds_v4` (app), in one zone. Only then, approve `create`: it plans again, and applies only if its summary is the same. **From that moment, 0.40 € an hour,** also if it fails halfway. The cluster, ~7 min; then it waits until the cluster takes its pass, and installs Argo CD at that revision, with no scenario of production, and so with no entrance from the internet. What Argo CD brings takes ~6 min more, and the job doesn't wait for it.

`main`, with the images that the CD signed; a branch of the session, if something has to be put right there, pushed; in the campaign, its tag. Then, on this computer:

```sh
eval "$(terraform -chdir=terraform/cluster output -raw credentials)"
kubectl config use-context kind-boutique           # az has just left kubectl on the new one
kubectl --context boutique-aks get nodes -L pool
```

Three nodes, two of `app` and one of `carga`. `kubectl` stays on kind, so that nothing done by hand goes to the wrong cluster. To look at this one, `--context boutique-aks`.

| What it says | What to do |
|---|---|
| `plan` says no | Nothing has been created, and `create` doesn't run. What it says first |
| `create` says that the plan isn't the one that was approved | Nothing has been applied: something changed between the two. The run again, and read the summary again |
| It stops halfway, cut or with an error | What it made is in the state, and costs. The run again: it goes on from there. If it is a permission, or a second time, step 6 |
| There are no machines free (`AllocationFailed`, `SkuNotAvailable`, `OverconstrainedZonalAllocationRequest`) | Step 6, with `-var zone=2`, and then `-var location=belgiumcentral`: the form has no zone |
| The cluster doesn't take its pass | It is on: the run again, or step 6 for Argo CD |

### 6. The same from this computer, if GitHub can't

As in the first session, and with the same comparison:

```sh
python3 terraform/session.py create cluster        # its plan, compared, and its summary: it applies nothing
python3 terraform/session.py apply cluster         # once you have said yes to the summary: ~7 min
eval "$(terraform -chdir=terraform/cluster output -raw credentials)"
kubectl config use-context kind-boutique
python3 terraform/session.py create argocd -var revision=main
```

`create cluster` goes on from what GitHub made, if it made something: what is already there it leaves. 4 to add for Argo CD, and it applies them.

### 7. What the session is for

**In the first, the questions** ([`azure/README.md`](../azure/README.md)):

```sh
python3 azure/check.py aks
```

The checkout has to be at the revision that Argo CD reads, pushed. It asks 28 questions in ~50 min, without anybody, and writes the answers in `azure/answers/`. At the end it says what to do, and what the machines have cost so far.

| What it says at the end | What to do |
|---|---|
| Everything has been answered | Step 8, now |
| To be put right | If it is a push to the branch of the session, that; 3 min, and only those questions again: `python3 azure/check.py aks <question>...`. One try each |
| Something has to be done again | Only that question, once more. If it says the same, step 8 |
| Nobody knows | What stopped it comes first. A question that nobody has answered isn't a yes |

**In the first two minutes** it says whether the cluster is the one that was asked for, and what it is like. If that is a «no», Ctrl+C and step 8: the rest isn't going to be worth its time. Ctrl+C leaves nothing of the questions in the cluster.

**In the second,** what section 2 of AGENTS.md says: the questions again, with the four of the CD at their end; calibrate the rate, fix the requests, limits and quota; the CD from end to end, with the staging and TLS; and a short round as the campaign will be. The part of the CD, with C as production ([ADR 0029](../docs/adr/0029-the-cd-with-the-cluster.md) and [0030](../docs/adr/0030-the-staging-and-the-way-into-the-cluster.md)):

```sh
python3 azure/check.py aks                                   # the 28; production, entrance and staging last, with C as production, and then none
CONTEXT=boutique-aks python3 argocd/scenario.py production boutique-c     # C plays production: Argo CD deploys it, and it follows main by itself
gh workflow run staging.yaml -R pgr866/microservices-demo --ref main -f pull=<the pull request of the digests>
```

**You:** approve the staging in the page of its run (the environment `azure`); ~5 min, and its summary says what each step saw. If it passed, merge the pull request of the digests: C takes the new images within 3 min, without stopping (in kind, 2 min 52 s and not one page failed). The entrance, `https://boutique-tfm.spaincentral.cloudapp.azure.com`, shows it meanwhile. Then, before the short round, which refuses to measure with a production:

```sh
CONTEXT=boutique-aks python3 argocd/scenario.py production none           # C taken down, and the entrance, its address and its certificate with it
```

**The short round, as the campaign will be, from GitHub** ([the note](../docs/notas/experiment.md)): a plan of one round with the rate that was calibrated, pushed to `main`, and then

```sh
gh workflow run experiment.yaml -R pgr866/microservices-demo --ref main -f plan=campaign/lab/<the short round>.toml -f rounds='[1]' -f revision=main
```

**You:** approve the round in the page of its run. It is the first time that this job runs in Azure. It keeps what it measures in the storage of the state, under `results/<plan>/`, and its page shows what so few runs can say. If it fails, the same round from here: `kubectl config use-context boutique-aks`, and `python3 campaign/campaign.py run campaign/lab/<the short round>.toml`.

The pull request of the digests has to be open that day, with all of `main` and its CI green: if there is none, `gh workflow run cd.yaml` the day before opens one.

### 8. Destroy it

```sh
gh workflow run infra.yaml -R pgr866/microservices-demo --ref main -f do=destroy
```

**You:** approve `destroy`. Argo CD and then the cluster, each only if its plan deletes what its state has: 4 and 6. If Argo CD doesn't go in 15 min, it says what holds it and goes on: the cluster takes it with it. At the end it says what the identity still sees: the cluster, what is in its group, and the CPUs and public addresses that Azure counts. **That isn't that nothing is left:** the group of the machines and the rest of the subscription it doesn't see. If it ends with an error, the run again; if it can't, from this computer:

```sh
python3 terraform/session.py destroy argocd -var revision=main     # if it takes more than 5 min, Ctrl+C and go on
python3 terraform/session.py destroy cluster
```

Then, always:

```sh
python3 azure/left.py                              # «Nothing is left»: the session is over
python3 terraform/net.py off
python3 terraform/session.py clean
```

**And look that nothing is left.** `Destroy complete!` speaks of what is in the state, and of nothing else; `left.py` asks Azure. If something is, it says what, what it costs and how to delete it, and it is asked again. `NOBODY KNOWS` isn't a yes. Only then the net goes, and the plans that are left, if any. And then the rest:

```sh
kubectl config delete-context boutique-aks; kubectl config delete-user clusterUser_boutique-cluster_boutique; kubectl config delete-cluster boutique
rm -rf ~/.kube/cache/kubelogin
az logout && az account clear
git push origin --delete session/2; git switch main; git branch -D session/2    # if there was a branch of the session
```

`az logout` leaves behind the cluster and its user in the file of `kubectl`, and the pass of `kubelogin`. The answers, in `azure/answers/`, aren't in any commit yet, and stay when the branch changes: they go into `main` with the next branch.

**You:** the next day, look at the cost in the portal (Cost Management, by resource). It arrives 8 to 24 hours late.

### If something goes wrong

| What | What to do |
|---|---|
| `session.py` or a job of `infra.yaml` says NO | Nothing has been applied, and the plan is deleted: what Terraform would do isn't what was decided. Look at what it says before going on; with the cluster on, that is the only thing to look at |
| GitHub doesn't run the job | GitHub may pause the workflows of this fork without a word: its page of Actions says so. Or this computer, steps 6 and 8 |
| `apply` fails halfway | What was created is in the state, and costs. `create` again: it goes on from there. Or `destroy` |
| `net.py look` says AZURE | az has lost its pass, and at its time the net would destroy nothing: step 1 again, now |
| The net goes off in the middle | It was its time: let it end, `net.py look`, and then `left.py`. If the session needed more, it was decided before |
| `destroy` fails or is cut | The same: repeat it until it says that there is nothing to destroy |
| It says that the state is locked | Somebody else is at it, or it was cut. If nobody is: `terraform force-unlock <the number that it says>` |
| It can't write the state, and leaves `errored.tfstate` | **Don't delete it:** it is the only one that knows what was created. `terraform state push errored.tfstate` |
| The state is lost | The version before: in the portal, `boutique-state`, the container `tfstate`. Otherwise, delete by hand what there is in `boutique-cluster`; `boutique-nodes` goes with the cluster |
| `destroy` is refused (`RequestDisallowedByPolicy`) | The session didn't have the second factor: `az logout`, and step 1 again |
| Argo CD doesn't go | The job says which application holds it, and what the Job that deletes them said ([fault 66](../docs/fault-catalog.md#66-a-hook-that-fails-says-only-its-name)). `destroy` the cluster, which takes it. In the next session, `create argocd` sees that it isn't there and installs it |
| This computer is lost with the cluster on | If it is on and with the network, the net at its time. If not, from any device, the portal: the cluster `boutique`, *Delete*. Terraform sees it the next time |
