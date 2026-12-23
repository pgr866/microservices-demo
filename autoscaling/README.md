# The autoscaler of frontend: a demo

The autoscaler (HPA, *HorizontalPodAutoscaler*) of a Deployment is a controller of Kubernetes that, every 15 s, asks how much CPU its pods are using, as a share of what each one reserves, and changes how many there are to keep that share near a target. Here it is shown on `frontend`, in scenario D of kind, and **out of the experiment**: no scenario of the campaign has one, since pods that come and go would change what is measured (AGENTS.md, Task 9; [ADR 0034](../docs/adr/0034-the-demo-of-the-autoscaler.md)). What was learned is in [`docs/notas/autoscaling.md`](../docs/notas/autoscaling.md), and its faults in the [catalog](../docs/fault-catalog.md) (70 to 72).

| File | What it is |
|---|---|
| [`hpa-frontend.yaml`](hpa-frontend.yaml) | The autoscaler: 2 to 8 pods of `frontend`, for 80 % of what its app reserves |
| [`demo.py`](demo.py) | The same load in steps against D, without the autoscaler and with it, and what it did |

## What it reads

**A small example.** In D, the app of each pod of `frontend` reserves 100m, a tenth of a CPU. If the two pods use 90m each, they are at 90 %; the target is 80 %, so the autoscaler asks for 2 × 90 / 80 = 2.25 pods, rounded up to 3. With a third pod each one uses ~60m, 60 %, and it stays there. It adds pods at once; it takes them away only when it hasn't needed them for 5 minutes, and it lets a difference of up to 10 % be.

**Where the readings come from:** metrics-server, which asks the kubelet of each node every 15 s and serves the last reading through the API server. kind has it at rest, as AKS does ([`metrics-server-values.yaml`](../values/kind/metrics-server-values.yaml)).

**Only the CPU of the app, not of the whole pod.** Each pod of D has two containers, the app and the proxy of Istio. The proxy reserves 20m and uses more than the app: with the CPU of the whole pod, the share is mostly the proxy's, and the autoscaler follows it (fault 71). So the metric is the container's (`ContainerResource`), `server`. In A and C the app reserves nothing, and a share of nothing can't be read: there an autoscaler does nothing.

**Its maximum fits in the quota of D,** with room for one pod more of `frontend`: 8, where the quota would let it reach 17. The CI counts it (`ci/checks.py autoscaling`).

## Run it

In kind, with a session open and nothing else deployed:

```sh
argocd/session.sh start
python3 autoscaling/demo.py                 # ~40 min: both runs, the comparison and each yes or no
python3 autoscaling/demo.py --only autoscaled --rates 20,60,100 --step 1m      # a shorter one
argocd/session.sh stop
```

Each run deploys D from scratch with Argo CD, sends it the load of the calibration ([`k6/calibrate.js`](../k6/calibrate.js): a warm-up, then steps of 2 min from 20 to 120 page loads a second), and takes it down. The run with the autoscaler creates it before the load, and after the load waits until it takes the pods away. Every 5 s it writes down what the autoscaler read and asked for, and the pods of `frontend` ready.

In `results/autoscaling/` (out of git):

| File | What it says |
|---|---|
| `demo.md` | A line per step: pods, the slowest pages (p95) and how much its limit braked `frontend`, in each run; how long the autoscaler took to have one more pod; which other service was braked most; and each yes or no |
| `<run>/hpa.csv` | Every 5 s: the pods asked for and ready, the share that the autoscaler read, and whether it could read it |
| `<run>/demo.json` | When the load began and ended, and what was checked of D after it |
| `<run>/...` | What [`k6/run.sh`](../k6/README.md) leaves of each run |

**Exit code 1 with a no.** It says yes or no to: metrics-server answers for every node; without the autoscaler, `frontend` stays at 2; the autoscaler reads its metric at every reading; it adds pods and never more than 8; it takes them away within 7 min of the load; k6 sent every step; and D is what git says, but for the pods of `frontend` after the run with the autoscaler, which Argo CD sees and doesn't undo.

## By hand

```sh
kubectl autoscale deployment frontend -n boutique-d --min=2 --max=8 --cpu=80%       # the whole pod: the proxy counts
kubectl get hpa frontend -n boutique-d -w                                         # the share it reads, and its pods
kubectl describe hpa frontend -n boutique-d                                       # why it did what it did
kubectl delete hpa frontend -n boutique-d                                         # the pods stay where it left them
```

Deleting the autoscaler doesn't give `frontend` back its two pods: they stay as many as it left, and D is no longer what git says (`argocd/scenario.py check` says so). `scenario.py up` deploys it again.

## With Argo CD

A scenario that follows git by itself and has an autoscaler fights it: git says 2 pods, the autoscaler asks for more, Argo CD puts them back to 2, and the autoscaler asks again (fault 72). [`argocd/lab/application-autoscaled.yaml`](../argocd/lab/application-autoscaled.yaml) is D with the autoscaler in git, and Argo CD told not to compare nor write the pods of `frontend`:

```sh
sed 's|targetRevision: main|targetRevision: lab/x|' argocd/lab/application-autoscaled.yaml | kubectl apply -f -
kubectl get application lab-autoscaled -n argocd -w
kubectl delete application lab-autoscaled -n argocd            # with its namespace
```

With a session open and D not deployed by the ApplicationSet: the two would write the same namespace.
