# The autoscaler, out of the experiment

Task 9. The autoscaler of a Deployment, shown on `frontend` in scenario D of kind, with the same load in steps without it and with it, and out of the campaign: no scenario of the experiment has one. Since 28 December 2026 it is part of [production](../../argocd/README.md#production) ([ADR 0040](../adr/0040-production-is-a-scenario-of-its-own.md)). What was decided is in [ADR 0034](../adr/0034-the-demo-of-the-autoscaler.md); how to see it, [below](#see-it-work); its faults, in the [catalog](../fault-catalog.md) (70 to 72).

## What it is

**A small example.** Two pods of `frontend` reserve 100m each, a tenth of a CPU, for the app. If each one uses 90m, they are at 90 % of what they reserve. With a target of 80 %, the autoscaler asks for 2 × 90 / 80 = 2.25 pods, rounded up to 3; with three, each uses ~60m, 60 %, and it stays there. When the load goes, the share falls, and after 5 minutes without needing them it takes the pods away.

**The autoscaler** (HPA, *HorizontalPodAutoscaler*) is an object that names a Deployment, a minimum and a maximum of pods, and a target; a controller of Kubernetes reads it every 15 s, computes how many pods would bring the share to the target, and writes that number in the Deployment, which creates or deletes pods. **Horizontal** because it changes how many pods there are, not how big each one is. It adds pods at once, takes them away only when no reading of the last 5 minutes asked for more (its *stabilization window*), and lets a difference of 10 % be, so as not to move for nothing.

**metrics-server** is where the readings come from: every 15 s it asks the kubelet of each node how much CPU and memory each container is using, keeps only the last one, and serves it through the API server as one more API (`metrics.k8s.io`). The autoscaler asks there, and so does `kubectl top`. It is not Prometheus: no history, only now. AKS brings it in every cluster; kind didn't have it.

**What a share needs:** that the container reserves something. In A and C the app reserves nothing, and there a target in % can't be read (fault 71). A target in millicores (`--cpu=200m`, 200m per pod) can: that one doesn't divide by anything.

## See it work

In kind, with scenario D, whose app reserves the same as that of production, and which the load can reach. The load goes up in two steps of 2 min, after a warm-up at the first one:

```sh
python3 argocd/scenario.py up boutique-d
kubectl create -n boutique-d -f kustomize/overlays/production/autoscaler.yaml
WARMUP=1m RATES=20,60 k6/run.sh boutique-d hpa calibration      # ~5 min
```

Meanwhile, in another terminal, the share that it reads and the pods that it asks for:

```sh
kubectl get hpa frontend -n boutique-d --watch
```

On 27 December 2026 it asked for 2 pods at 20 page loads a second and 4 at 60, which is its maximum now, and began to take them away 5 minutes after the load. At the end `k6/run.sh` says that the run isn't valid, and is right: with more pods, D isn't what git says. To take it down, `python3 argocd/scenario.py down boutique-d`.

## How it was done

The demo of 18 December 2026:


- **On `frontend` of D,** from 2 pods, those of git, to 8, for 80 % of what its app reserves. The same autoscaler, with a maximum of 4, is that of production ([`autoscaler.yaml`](../../kustomize/overlays/production/autoscaler.yaml)). D is the only scenario whose app reserves CPU and has two pods to start with.
- **The CPU of the app, not of the whole pod** (`ContainerResource`, the container `server`): the proxy of Istio reserves 20m and uses as much as the app or more, and with it the autoscaler followed the proxy (fault 71).
- **Its maximum fits in the quota of D:** the quota would let it reach 17 pods of `frontend` and still take one more for a rollout; 8 is enough for the load. Chosen so, as Task 9 asks, so that the quota never stops it.
- **metrics-server 0.8.0, the one AKS brings, at rest in kind,** installed by Argo CD with the tools and only where the cluster isn't AKS: a second one there would fight the one of Azure for the same API. In `kube-system`, as in AKS, with a project of Argo CD of its own that may only write there the kinds its chart has ([`metrics-server-values.yaml`](../../values/kind/metrics-server-values.yaml)). It reserves what it uses, 10m and 64 MiB.
- **The demo** ([a script](https://github.com/pgr866/microservices-demo/blob/e6da8edb/autoscaling/demo.py) that went on 27 December 2026, once it had said what follows; now, [the commands](#see-it-work)): D from scratch, the load of the calibration ([`k6/calibrate.js`](../../k6/calibrate.js): 3 min of warm-up, then steps of 2 min of 20, 40, 60, 80, 100 and 120 page loads a second), and D taken down; first without the autoscaler, the control, then with it, and after the load the wait until it takes the pods away. Every 5 s it writes down what the autoscaler read and asked for and the pods ready; at the end, from Prometheus, how much its CPU limit braked `frontend` in each step, and which other service it braked most. It says yes or no to what has to be true for the comparison to mean anything.
- **Nothing of the experiment changes.** No scenario that is measured has the autoscaler; the campaign and its scripts are the same; and `argocd/scenario.py check`, which looks that a scenario is what git says, calls D with an autoscaler not valid, as it has to: its pods aren't those of git.

## Why so

- **Out of the experiment** ([the design](../experiment.md#method)): pods that come and go in the middle of a run would change what each scenario is, and the comparison of the four would be of four things that change on their own. And in AKS there is little room: with D, the two machines of the shop kept 140m and 230m free in the first session, and a pod more of `frontend` reserves 120m, so two more at most; with no autoscaler of the machines, a third would wait, `Pending`.
- **metrics-server at rest, and not only during the demo** (decided by the author): AKS has it always, so kind with it is closer to what is measured there; Argo CD keeps it as the other tools, and brings it back if it goes. Its price is that a namespace can't be deleted while it is down (fault 70), which in AKS is the same. Because it changes the cluster where kind measures, the short plan was repeated (below).
- **With the control, the same load without it** (decided by the author): without it, what the autoscaler gives can't be told from what the run would have done anyway.
- **The fight with Argo CD, provoked and written down, and the way out in a lab** (decided by the author) (fault 72).
- **The defaults of the autoscaler, untouched:** 15 s between readings, 5 min before taking pods away, 10 % of tolerance. The demo shows them, not a tuning.

## What it showed

The same load twice against D, on 18 December 2026 (`results/autoscaling/`, out of git):

| Page loads a second | Pods without | Slowest pages (p95) without | `frontend` braked without | Pods with | p95 with | `frontend` braked with | One more pod after |
|---|---|---|---|---|---|---|---|
| 20 | 2 | 35 ms | 0 % | 2 | 36 ms | 0 % | |
| 40 | 2 | 35 ms | 0 % | 3 | 37 ms | 0 % | 119 s |
| 60 | 2 | 39 ms | 4 % | 4 | 41 ms | 0 % | 61 s |
| 80 | 2 | 62 ms | 37 % | 5 | 60 ms | 0 % | 50 s |
| 100 | 2 | 179 ms | 97 % | 7 | 159 ms | 0 % | 50 s |
| 120 | 2 | 326 ms | 95 % | 8 | 313 ms | 0 % | 51 s |

- **It does what it says.** It read its metric 16 s after it was created and at every reading after; it added pods as the load went up, up to its 8; and it took them away 5 min 23 s after the load, its 5 minutes and one reading.
- **It arrives late.** Each pod more was ready ~50 s after the step began: 15 s for metrics-server to read, up to 15 for the autoscaler to look, and the rest for the pod to start. At 40, where the share stayed at 88 %, within its 10 %, two minutes. Those seconds, the pages are as slow as without it.
- **It took the brake off `frontend`, and the shop wasn't faster.** Without it, the limit of 200m braked `frontend` in 37 % of its periods of 100 ms at 80 page loads a second, and in 97 % at 100; with it, in none. And yet the slowest pages were the same, within what a run varies: in a first try, the same run without it gave 86 ms at 80, where this one gave 62. Both runs held 80 and fell at 100.
- **Because the brake moved to the next ones.** With `frontend` free, at 120 page loads a second the limit braked `recommendationservice` in 43 % of its periods and `currencyservice` in a quarter, which the autoscaler doesn't touch; and in kind the five nodes share the eight cores of the computer, so a pod more doesn't bring a CPU more, it shares the same ones. An autoscaler helps the service it scales only when that service is the one that holds the rest back, and the machines have room.

## With Argo CD

A scenario that follows git by itself and has an autoscaler fights it (fault 72): git says 2 pods, the autoscaler asks for more, Argo CD puts them back to 2, and the autoscaler asks again. With D as production and an autoscaler that asked for 3, 12 changes of the Deployment and some 16 pods created and killed in two minutes, and then less often, never stopping.

**The way out is to say who writes each field.** [`application-autoscaled.yaml`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/argocd/lab/application-autoscaled.yaml), since deleted, deploys D with the autoscaler in git, and tells Argo CD neither to compare the pods of `frontend` nor to write them when it syncs. With 80 page loads a second, the autoscaler took `frontend` from 2 to 5 pods, and Argo CD stayed `Synced` without touching one.

**Production does it in a simpler way:** git doesn't say how many pods `frontend` has, so there is nothing to compare. With 80 page loads a second, from 2 to 4 pods, Argo CD `Synced`, and a commit in the middle that changed `frontend` without touching how many there are.

**Deleting the autoscaler doesn't give the pods back:** `frontend` stays with as many as it left, and the scenario is no longer what git says until it is deployed again.

## How it was tried

- **The demo, whole:** each yes, both runs valid, D what git says before and after the control, and after the other different only in the pods of `frontend`, which Argo CD saw.
- **By hand, first:** `kubectl autoscale` on D, which reads the whole pod, followed the proxy (fault 71); on A, nothing could be read.
- **metrics-server down, and without `--kubelet-insecure-tls`** (fault 70), with Argo CD told to leave it alone and given it back after: Argo CD put it as git says.
- **Broken on purpose, 13 things, each noticed by the checks that the CI had until 27 December 2026** ([ADR 0038](../adr/0038-the-tools-check-and-sign.md)): a metric of the whole pod, a container that isn't in D, a minimum that isn't the one of git, a maximum past the quota, the project of metrics-server without `APIService` or the project `tools` in its place, metrics-server also in AKS or nowhere, a value misspelled, the project missing for Terraform, and three changes of the judgement of the demo (a control that moved, any difference with git, one pod more counted wrong). The first broke the check instead of saying why; now it says it. The rule of the projects is new, for every tool: until now only a cluster said that a project didn't let a chart write one of its objects.
- **The short plan, repeated in kind with metrics-server at rest** (decided by the author): the six runs valid at the first try. A and B served again at 3.1 and 3.2 s, C and D without noticing, Kyverno in milliseconds with the new pod (12.3 in B, 59.1 in D in a minute when the whole admission was slow), and the intruder in A and not in B: what it said before.

## How it fails

| What | What is seen | Fault |
|---|---|---|
| metrics-server down, or not reading the kubelets | `<unknown>` in the autoscaler, the pods never move; a namespace that doesn't finish being deleted | 70 |
| The CPU of the whole pod | The autoscaler follows the proxy, and adds pods before the app needs them | 71 |
| An app that reserves nothing | «missing request for cpu», and nothing moves; but its minimum is applied at once | 71 |
| Two autoscalers on the same pods | Both stop, `AmbiguousSelector` | 71 |
| Argo CD following git, and an autoscaler | Pods created and killed every few seconds, then minutes, for ever | 72 |
| The autoscaler deleted | The pods stay where it left them | — |

## Pending

Nothing. In AKS it was seen with production in [the second session](azure-session.md#the-second-session): it reads the CPU a few minutes after the shop is up.
