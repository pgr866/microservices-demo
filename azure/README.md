# Azure

What is asked of the cluster on the day that it is on, and what GitHub does in Azure. The whole session, step by step, is in [`terraform/README.md`](../terraform/README.md#a-session); what the first one answered, in the [note](../docs/notas/azure-session.md).

| File | What it is |
|---|---|
| [`check.py`](check.py) | The questions of a session: whether everything that was tried in kind works in AKS |
| [`aks.toml`](aks.toml), [`kind.toml`](kind.toml) | What each cluster has to be |
| [`answers/`](answers) | What each session in Azure answered |
| [`left.py`](left.py) | Whether anything of a session is still in Azure, costing |
| [`infra.py`](infra.py) | What GitHub does: gets into Azure, plans, creates and destroys |
| [`staging.py`](staging.py) | The staging of the CD ([`ci/README.md`](../ci/README.md#the-staging)) |
| [`public.py`](public.py) | Takes out of what is written down whatever says whose account it is |

## The questions

```sh
python3 azure/check.py list                     # the 28 questions, and how long each takes
python3 azure/check.py aks                      # all of them, ~50 min
python3 azure/check.py aks breaker mesh         # only these
python3 azure/check.py kind                     # the rehearsal

python3 azure/left.py                           # at the end, also when the cluster is gone
```

The checkout has to be at the commit that Argo CD reads. The cluster is the one that is named, whatever `kubectl` is on.

| Answer | What it is | What to do |
|---|---|---|
| **yes** | It was looked at, and it is so | |
| **no: it is only written down** | It is different, and nothing depends on it | Nothing that day |
| **no: it is put right from here** | A name, a number or a file of ours | One try, with a push. Otherwise, from home |
| **no: something has to be done again** | A part of the experiment can't be as it was designed | Ask it once more. If it says the same, destroy the cluster |
| **not looked at** | What it needs said no, or the question broke | It isn't a yes: ask it once that is put right |

Every «no» says what to do ([ADR 0019](../docs/adr/0019-the-questions-of-a-session.md)). In the cluster it leaves nothing. The answers go to `answers/`, without anything that says whose account it is, and are added to git by hand; `check.py compare` says what changed between two sessions.

The last questions put a production, so they go at the end: `production`, `entrance` and `staging`. Before them, `copies` asks how often a new pod waits seconds for its signature, with the three copies of Kyverno of AKS ([ADR 0029](../docs/adr/0029-the-cd-with-the-cluster.md)).

## From GitHub

[`infra.yaml`](../.github/workflows/infra.yaml) creates and destroys the cluster and Argo CD ([ADR 0031](../docs/adr/0031-the-pipeline-that-creates-and-destroys.md)). How it gets in without a password is in the [note](../docs/notas/terraform.md#how-github-gets-in-without-a-password).

```sh
gh workflow run infra.yaml -R pgr866/microservices-demo --ref main                                  # ask: it creates nothing
gh workflow run infra.yaml -R pgr866/microservices-demo --ref main -f do=create -f revision=main   # in a session
gh workflow run infra.yaml -R pgr866/microservices-demo --ref main -f do=destroy                   # at its end
```

The author approves each job in the page of the run, where the answers are too.

| Question | What it looks at |
|---|---|
| `paper`, `door` | GitHub signs who the job is, and Azure changes that for a pass |
| `environment` | Somebody has to approve it, and only from `main` |
| `state` | The state of Terraform can be read, is locked while it plans, and is left free |
| `plan` | It would create what [`ci/terraform.toml`](../ci/terraform.toml) says, and touch nothing else |
| `permissions`, `beyond` | It has its permissions and no other, and sees nothing outside of its groups |
| `deletes` | It may delete what it creates |
| `revision` | What Argo CD will deploy is on GitHub |

**To create,** `plan` writes what it would create; the author reads it and approves `create`, which goes on only if its plan says the same. **To destroy,** one job. If a run is cut, the same one again goes on from there. Whether nothing is left, only `left.py` says, from the computer of the author.

Until the bootstrap of the second session, `permissions` and `beyond` say no, and are right: they see the group of the old registry of Azure ([ADR 0027](../docs/adr/0027-aks-reads-the-registry-of-github.md)).
