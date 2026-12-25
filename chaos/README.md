# The faults of the experiment (Chaos Mesh)

[Chaos Mesh](https://chaos-mesh.org) provokes the faults of the campaign while the load runs. The measurements and why it is like this are in the [note](../docs/notas/chaos.md); how it goes wrong without a word, in the [catalog](../docs/fault-catalog.md) (39 to 42). The intruder and the noisy neighbor aren't here, because they are pods: [`isolation/`](../isolation/README.md).

| File | What it is |
|---|---|
| [`e2-pod-kill.yaml`](e2-pod-kill.yaml) | **E2:** kills one pod of the catalog |
| [`e2b-gray.yaml`](e2b-gray.yaml) | **E2b, a gray failure:** for 90 s, one pod of the catalog doesn't answer those that call it, and Kubernetes sees it as healthy as ever |
| [`inject.py`](inject.py) | Provokes one of them at its moment, looks at whether it really happened, and deletes it |

With the scenario up ([`argocd/README.md`](../argocd/README.md#a-scenario)), from the root of the repo:

```sh
FAULT=chaos/e2-pod-kill.yaml k6/run.sh boutique-a a-1     # the load, the witness and the fault at minute 2 of the measurement
FAULT=chaos/e2b-gray.yaml k6/run.sh boutique-c c-1
kubectl get podchaos,networkchaos -A                      # what is on
```

It leaves in `results/<run>/` what happened (`fault.json`) and what it cost (`mttr.json`, from [`k6/mttr.py`](../k6/mttr.py)).

## What inject.py looks at

`kubectl` says `created` for any experiment that is well written, even if it does nothing. So, in each run:

- **Before the load:** no experiment left from another run, Chaos Mesh ready on every node of the scenario, the namespace open to it ([`kustomize/components/chaos`](../kustomize/components/chaos/kustomization.yaml)) and pods to pick.
- **Once created:** it reached its pods within 15 s, and killed no more than it says.
- **While the gray failure is on:** its pod stays ready, without a restart.
- **At the end:** it ended on time, and nothing of it is left.

If something isn't as it should be, the run ends with `NOT VALID` and the reason, and is repeated. The moment of the fault, from which every recovery time counts, is the one that Chaos Mesh writes in its log, to the millisecond.

Argo CD installs Chaos Mesh, but never an experiment: it would create it again each time that it was deleted.
