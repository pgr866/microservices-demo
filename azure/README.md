# The questions of a session in Azure

What is asked of the cluster on the day that it is on, at 0.40 € an hour, with one command; the same questions, rehearsed in kind; and, at the end, whether anything is left in Azure. Why these questions, what kind can say of them and what only Azure can, and where a «everything is fine» hasn't looked at anything: [the note](../docs/notas/azure-session.md). When to stop, and what a «no» means, written before asking: [ADR 0019](../docs/adr/0019-the-questions-of-a-session.md). The whole session, step by step: [`terraform/README.md`](../terraform/README.md#the-first-session).

| File | What it holds |
|---|---|
| [`check.py`](check.py) | Asks the 25 questions, in order, and writes down the answers |
| [`aks.toml`](aks.toml), [`kind.toml`](kind.toml) | What has to be true of each cluster: its context, its machines, what is put in them |
| [`left.py`](left.py) | Asks Azure whether anything of a session is still there. It needs no cluster |
| [`answers/`](answers) | What each session answered, with the versions of everything. The one of kind is the rehearsal |

## Use

```sh
python3 azure/check.py list                     # the questions, how long each takes, and the worst that its «no» can mean
python3 azure/check.py aks                      # all of them, ~30 min
python3 azure/check.py aks breaker mesh         # only these: what they need from the others, they do by themselves
python3 azure/check.py compare azure/answers/aks-2026-12-10.json azure/answers/aks-2027-01-14.json

python3 azure/left.py                           # at the end, also when the cluster is gone
python3 azure/left.py --keep registry           # if the images are kept for the next session
```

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

**A new question** goes in its place of `check.py`: what it needs, and the worst that its «no» can mean, go with it. It isn't finished until it has been seen to say no.
