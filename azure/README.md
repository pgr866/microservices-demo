# The questions of a session in Azure

What is asked of the cluster on the day that it is on, at 0.40 € an hour, with one command; the same questions, rehearsed in kind; and, at the end, whether anything is left in Azure. Why these questions, what kind can say of them and what only Azure can, and where a «everything is fine» hasn't looked at anything: [the note](../docs/notas/azure-session.md). When to stop, and what a «no» means, written before asking: [ADR 0019](../docs/adr/0019-the-questions-of-a-session.md). The whole session, step by step, with the plan that is checked and the net: [`terraform/README.md`](../terraform/README.md#a-session).

| File | What it holds |
|---|---|
| [`check.py`](check.py) | Asks the 29 questions, in order, and writes down the answers |
| [`aks.toml`](aks.toml), [`kind.toml`](kind.toml) | What has to be true of each cluster: its context, its machines, what is put in them |
| [`left.py`](left.py) | Asks Azure whether anything of a session is still there. It needs no cluster |
| [`infra.py`](infra.py) | What GitHub does in Azure: it gets in, says what it may do there and what it may not, and plans the cluster. It creates nothing. And the way into the cluster of AKS from a pass of Azure, which the staging uses |
| [`staging.py`](staging.py) | The staging of the pull request of the digests: scenario B with its images, by Argo CD, with the test of the shop, and then nothing ([`ci/README.md`](../ci/README.md#the-staging)) |
| [`public.py`](public.py) | Takes out of what is written down whatever says whose account it is. The other three use it |
| [`answers/`](answers) | What each session answered, with the versions of everything. The one of kind is the rehearsal; `aks-2026-12-05`, the first session ([what it said](../docs/notas/azure-session.md#the-first-session)) |

## Use

```sh
python3 azure/check.py list                     # the questions, how long each takes, and the worst that its «no» can mean
python3 azure/check.py aks                      # all of them, ~50 min
python3 azure/check.py aks breaker mesh         # only these: what they need from the others, they do by themselves
python3 azure/check.py compare azure/answers/aks-2026-12-10.json azure/answers/aks-2027-01-14.json

python3 azure/left.py                           # at the end, also when the cluster is gone
```

`left.py` is also the last thing that the net of a session does ([`terraform/net.py`](../terraform/net.py)), if it has to go off: what it says goes into the log of the net, and into the answers of the day.

The checkout has to be at the commit that Argo CD reads, pushed. In kind, with a session open and the tools at the same branch:

```sh
kubectl patch application tools -n argocd --type merge -p '{"spec":{"source":{"targetRevision":"feat/x"}}}'
argocd/session.sh start feat/x
python3 azure/check.py kind
argocd/session.sh stop
kubectl patch application tools -n argocd --type merge -p '{"spec":{"source":{"targetRevision":"main"}}}'
```

## The answers

| | What it is | What to do |
|---|---|---|
| **yes** | It was looked at, and it is so. It says what was looked at | |
| **no: it is only written down** | It is different, and nothing depends on it | Nothing that day |
| **no: it is put right from here** | A name, a number or a file of ours | One try, if it is a push and a wait of 3 min, and only that question again. Otherwise, from home |
| **no: something has to be done again** | A part of the experiment can't be as it was designed. It says which, and the way out | Ask it once more. If it says the same, destroy the cluster: more time gives no more answers |
| **not looked at** | What it needs said no, or the question broke | It isn't a yes. Once what stops it is put right, it is asked |

Every «no» says what to do. A «no» doesn't stop the others, but for those that have no sense without it. The exit code is 0 only if all of them are yes.

## The cluster is the one that is named

The scripts of the experiment use the cluster that `kubectl` is on, which is kind almost always. `check.py` doesn't: it takes the context that its file says, and makes a kubeconfig of its own with that one and no other, for itself and for all that it starts. So `kubectl config use-context`, before or in the middle, changes nothing, and `kubectl` can stay on kind the whole day. The first question is whether the machines behind that name are of Azure or of kind; if they aren't, nothing else is asked.

## What it leaves

In the cluster, nothing, also if it is cut with Ctrl+C. Killed with `kill -9`, the next one takes away what was left, as the campaign does.

In `results/azure/<cluster>-<date>/`, outside git, what each run left. In `answers/`, one file for each day: the last answer to each question, those before it, and the facts, which are what two sessions are compared by. It has no identifier of the account, nor an address, nor the name of the registry, and the CI looks for them: it goes into git by hand, in the next branch.

## What is different in each cluster

Only what the two `.toml` say. The questions are the same code. What kind can't have is tried on an AKS that isn't there ([`ci/fake_aks.py`](../ci/fake_aks.py)), in each pull request: as it was planned, every question that only reads says yes; with one thing different each time, the one that it is for says no.

**A «no» can be the question's.** In the first session, `reserved` said that Cilium reserves nothing: it asks for its CPU in a container of start, which the scheduler counts and the question didn't. Now it counts as the scheduler does (its containers, or the biggest of start if that is more), and the AKS that isn't there asks for Cilium's CPU the same way, with a list that says it reserves nothing, so that it is seen to say no. Before putting a list right from a «no», `kubectl describe node`.

**Some «no» are expected in AKS.** `counters` says no there, since the API server is two copies with their own counters: it is only written down, if the rules that read them say nothing, as they should. The time of the admission of a pod (H4b) comes from Kyverno and istiod ([ADR 0022](../docs/adr/0022-the-time-of-the-admission.md)), and `kill` says whether they gave it for the pod that took the place of the one killed.

**Four questions for the second session,** at the end, since they put a production and D doesn't fit next to it ([ADR 0029](../docs/adr/0029-the-cd-with-the-cluster.md) and [0030](../docs/adr/0030-the-staging-and-the-way-into-the-cluster.md)). Before them, `copies`, in D: six pod-kills of the catalog, a minute and a quarter apart, and for each new pod how long Kyverno took and which of its copies answered. With one copy, as in kind, it never pays the signature; with three, as in AKS, it may, and it is a result of H4b: it is only written down. Then `production`, C deployed by Argo CD by itself, at this commit, and the campaign refusing to measure; `entrance`, the production by HTTPS from this computer, by its name, with a certificate that it believes, HSTS and the cookie `Secure`, and 301 by HTTP (in kind, through a port-forward and with the test authority of the cluster); and `staging`, the script of the staging, from here, next to C. At the end the production goes, as everything else. **The questions don't start with a production:** they deploy D and A, which don't fit next to one.

**A new question** goes in its place of `check.py`: what it needs, and the worst that its «no» can mean, go with it. It isn't finished until it has been seen to say no.

## From GitHub

The pipeline that creates and destroys the cluster and Argo CD (AGENTS.md, Task 11; [ADR 0031](../docs/adr/0031-the-pipeline-that-creates-and-destroys.md)). How it gets in without a password, and what each barrier is for: [the note](../docs/notas/terraform.md#how-github-gets-in-without-a-password); how it creates and destroys: [the note too](../docs/notas/terraform.md#the-pipeline-that-creates-and-destroys).

```sh
gh workflow run infra.yaml -R pgr866/microservices-demo --ref main                                  # ask: it creates nothing
gh workflow run infra.yaml -R pgr866/microservices-demo --ref main -f do=create -f revision=main   # in a session
gh workflow run infra.yaml -R pgr866/microservices-demo --ref main -f do=destroy                   # at its end
gh run list -R pgr866/microservices-demo --workflow infra.yaml --limit 1        # the page of the run, where the author approves each job
```

**To ask,** it takes 40 s from the approval, costs nothing, and the answers are in the summary of the run:

| Question | What it looks at | If it says no |
|---|---|---|
| `paper` | GitHub signs who the job is, and it is of the environment, from `main` | The job, in `infra.yaml`, or the rules of the environment |
| `door` | Azure changes that paper for three passes, what there is, the state and the clusters, and only sees this subscription | Azure says why. What it believes and what the paper says are different in some letter |
| `environment` | Somebody has to approve it, it only admits `main`, and `main` is protected | `terraform/bootstrap.sh` puts the first two back |
| `state` | The state of Terraform is read, locked while it plans, and left free | Locked: a session that is open, or one that was cut |
| `plan` | It would create what `ci/terraform.toml` says, and touch nothing else. To create, what is already there it leaves | The code has changed, or the cluster is already there, costing |
| `permissions` | Those of `ci/terraform.toml`, and no other that it can see | Somebody gave one by hand |
| `beyond` | It sees nothing outside of its groups, and can't do what isn't of its work | First, what the owner sees: the end of `terraform/bootstrap.sh` |
| `deletes` | Its roles let it create and delete each kind of thing that `terraform/cluster` creates. What a policy of Azure says, only doing it says | `terraform/bootstrap.sh`: without it, a session could be created and not destroyed |
| `revision` | To create, what Argo CD will deploy is a branch, a tag or a commit of this repository | A name that isn't on GitHub, or isn't a name |

**To create,** the same job `plan` writes in the summary what it would create; the author reads it and approves `create`, whose steps are `paper`, `door`, `approved` (what `plan` wrote), `revision`, `cluster` (only if its plan says the same), `inside` (the cluster takes the pass, up to 5 min) and `argocd`. **To destroy,** one job: `paper`, `door`, `argocd` (if it doesn't go, it says what holds it, and the next one goes on), `cluster` and `left`, what the identity still sees. Whether nothing is left, only `left.py` says, from the computer of the author.

A run that is cancelled leaves the state free, and what Terraform did in it: the same run again goes on from there.

**On 17 December 2026** ([the run](https://github.com/pgr866/microservices-demo/actions/runs/50126817464)), six yes, and Azure gives the pass for the clusters. And two «no» that were right, until the bootstrap of the second session deletes what they see: `permissions` and `beyond`, both of the group of the old registry of Azure, with a permission of the identity in it ([ADR 0027](../docs/adr/0027-aks-reads-the-registry-of-github.md)).

**Here, after `az login`,** `python3 azure/infra.py` asks the same to the author: `paper` and `door` aren't looked at, and `permissions` and `beyond` have to say no, since the owner may do everything. Creating and destroying, here, are of [`terraform/session.py`](../terraform/session.py).
