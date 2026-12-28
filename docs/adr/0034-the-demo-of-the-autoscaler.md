# 0034. The demo of the autoscaler: on frontend of D, by the CPU of its app, with metrics-server at rest in kind only, and out of the campaign

- Status: Accepted; the script that ran both loads and compared them went on 2026-12-27, once it had: what is left is the autoscaler, in production since [0040](0040-production-is-a-scenario-of-its-own.md), and the commands to see it work
- Date: 2026-12-18

## Context

Task 9 asks for the autoscaler (HPA) of `frontend` as a demo apart, in kind, out of the factorial: pods that come and go would change what each scenario is in the middle of a run, and in AKS there is no CPU for a machine more ([ADR 0017](0017-three-machines-in-aks.md)). What was in the way:

- **A target in % is a share of what a container reserves,** and only B and D reserve anything for the app. D also has two pods to start with, those of the resilience factor and its budget of disruptions.
- **Each pod has two containers,** the app and the proxy of Istio, which reserves 20m, chosen so that 21 of them fit in AKS, and uses as much CPU as the app or more. Tried by hand: with the CPU of the whole pod, at 20 page loads a second the autoscaler read 112 % where the app alone was at 45 %, and added a pod (fault 71).
- **kind had no metrics-server,** where the autoscaler reads; AKS brings its own, 0.8.0 in the first session.
- **A scenario that follows git and has an autoscaler fights it** over the pods (fault 72), and `argocd/scenario.py check` calls a scenario with pods that aren't those of git not valid.
- **The quota of D** has to let the autoscaler reach its maximum: if it stopped it, that would be how it was sized, not a finding (AGENTS.md, Task 9).

## Decision

**On `frontend` of D, from its 2 pods to 8, for 80 % of what its app reserves, by the CPU of the container `server` (`ContainerResource`), not of the whole pod.** The quota of D would let it reach 17 and still take one pod more for a rollout: it never stops it. The defaults of the autoscaler stay: 15 s between readings, 5 min before taking pods away, 10 % of tolerance.

**metrics-server 0.8.0, the version of AKS, at rest in kind** (decided by the author), installed by Argo CD with the tools only where the cluster isn't AKS, which brings its own and would have two fighting for the same API. In `kube-system`, as in AKS, with a project of Argo CD of its own, `metrics`, that may write only there and only the kinds its chart has. The other way was to install it only for the demo, outside Argo CD.

**The demo is the same load in steps twice, without the autoscaler and with it** (decided by the author), each against D deployed from scratch, the load of the calibration ([ADR 0006](0006-calibration-of-the-rate.md)) and D taken down after; it writes down every 5 s what the autoscaler read and asked for, and, from Prometheus, how much the limits braked `frontend` and the rest at each step ([`autoscaling/demo.py`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/autoscaling/demo.py)). It says yes or no to what the comparison needs to mean anything.

**Out of the campaign:** the autoscaler lives in `autoscaling/`, in no overlay nor in the ApplicationSet; nothing of the experiment changes, and its check goes on calling D with an autoscaler not valid.

**The fight with Argo CD, provoked and written down, with the way out in a lab** (decided by the author): [`application-autoscaled.yaml`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/argocd/lab/application-autoscaled.yaml) (deleted on 23 December 2026), D with the autoscaler in git, and Argo CD told neither to compare the pods of `frontend` nor to write them (`ignoreDifferences`, `RespectIgnoreDifferences`). The template of the production doesn't change: no scenario has an autoscaler.

## Consequences

- **kind has one tool more at rest,** 3m of CPU and 63 MiB, and is closer to AKS. While metrics-server is down, a namespace isn't deleted (fault 70), so neither is a scenario between two runs; Argo CD brings it back in seconds, and in AKS it is the same. The short plan was repeated in kind with it.
- **What the demo said in kind:** the autoscaler takes the brake off `frontend` (97 % of its periods braked without it at 100 page loads a second, none with it), each pod more ~50 s after the load goes up, and takes them away 5 min after; but the shop wasn't faster, since the brake moved to the services that it doesn't scale and the nodes of kind share the same CPUs ([note](../notas/autoscaling.md)).
- **An autoscaler in a scenario that follows git needs the way out of the lab.** If a production ever has one, its template takes it.
