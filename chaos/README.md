# The faults of the experiment (Chaos Mesh)

The faults that the campaign provokes while the load runs, as objects of [Chaos Mesh](https://chaos-mesh.org), and the script that provokes one at its moment and checks that it happened (Task 12). What Chaos Mesh is, the measurements and what they mean are in the [note](../docs/notas/chaos.md); how it goes wrong without a word, in the [fault catalog](../docs/fault-catalog.md) (39 to 42); what counts in a gray failure, in [ADR 0007](../docs/adr/0007-cost-of-a-gray-failure.md); its values, in [`chaos-mesh-values.yaml`](../values/chaos-mesh-values.yaml). The intruder and the noisy neighbor of E3 aren't experiments of Chaos Mesh, but pods: [`isolation/`](../isolation/README.md).

| File | What it holds |
|---|---|
| [`e2-pod-kill.yaml`](e2-pod-kill.yaml) | E2: kill one pod of the catalog |
| [`e2b-gray.yaml`](e2b-gray.yaml) | E2b: for 90 s, one replica of the catalog and its callers drop what they send each other, and its probes still pass |
| [`inject.py`](inject.py) | Provokes one of them at its moment of a run, follows it, deletes it, and says whether the run is valid; `k6/run.sh` calls it |
| [`lab/e2b-no-target.yaml`](lab/e2b-no-target.yaml) | E2b with its target forgotten, which isn't a gray failure (fault 41) |

## In a run

```sh
FAULT=chaos/e2-pod-kill.yaml k6/run.sh boutique-a a-1     # the load, the witness and the fault at minute 2 of the measurement
FAULT=chaos/e2b-gray.yaml k6/run.sh boutique-c c-1
```

The scenario must be up ([`argocd/README.md`](../argocd/README.md#a-scenario)) and its namespace open to Chaos Mesh, which its overlay does ([`kustomize/components/chaos`](../kustomize/components/chaos/kustomization.yaml)). The experiments name no namespace: each is created in that of its scenario, and picks its pods there, so the same two files serve the four scenarios and C′.

What the fault adds to `results/<run>/`, next to what the load leaves ([`k6/README.md`](../k6/README.md#run)):

| File | What it holds |
|---|---|
| `fault.json` | Which pod, when it started and ended, the pods that replaced those killed, and the problems |
| `fault-object.json` | The experiment as Chaos Mesh left it, with its status |
| `mttr.json` | What it cost: the two recovery times of a pod-kill, or the failures of a gray one ([`k6/mttr.py`](../k6/mttr.py)) |

`run.sh` exits with 1, and prints `NOT VALID` with the reason, if the fault wasn't the one asked for. Such a run is repeated, never analyzed.

## What inject.py checks

`kubectl` says `created` for any experiment that is well written, whatever it does next: what happened is only in its status, its events and the log of the controller. So the script looks:

- **Before the load starts:** no experiment left anywhere (one that picked no pod is still armed, fault 39); the controller ready; its agent on every node with pods of the scenario; the namespace open; pods for the selector and the target to pick, all of them ready.
- **Once created:** the fault reached every pod it chose within 15 s (it takes about 1 s), and no more pods were killed than it says (fault 40).
- **While a gray failure is on:** its replica stays ready, without a restart (fault 41).
- **At the end:** it ended when its duration was over (fault 42), and the object is gone. It is deleted however the script ends, also on Ctrl+C or a cancelled pipeline. If even the script is killed, the fault still ends by itself, since its duration is in the object, and the object left behind stops the next run.

## When it happened

Chaos Mesh writes the moment it acted in two places: in the status of the object, to the second, and in the log of its controller, to the millisecond. The origin of every time of a run is the first `apply chaos` of the experiment in that log; for a pod-kill, 25 ms before the app got its SIGTERM. With the status, the second recovery time of the same kill came out 0.5 s longer.

```sh
kubectl logs -n chaos-mesh -l app.kubernetes.io/component=controller-manager --tail=-1 | grep -E 'apply chaos|recover chaos'
kubectl get podchaos,networkchaos -A                                                   # what is on
kubectl get networkchaos e2b-gray -n boutique-c -o jsonpath='{.status}'                # what it reached, and when
```

```text
2026-12-02T10:13:42.485Z  INFO  records  records/controller.go:151  apply chaos  {"name": "e2-pod-kill", "namespace": "boutique-a", "kind": "PodChaos", "id": "boutique-a/productcatalogservice-787bd44888-ht6jt"}
```

The duration of a fault counts from the creation of the object, not from the moment it goes on.

Argo CD deploys Chaos Mesh, never an experiment: it would create it again whenever it was missing. It doesn't touch the annotation that opens the namespace, which is in git, nor the `podnetworkchaos` objects that the controller keeps there, which it didn't create.

## By hand

```sh
kubectl create -n boutique-c -f chaos/e2b-gray.yaml        # create, never apply: again, apply does nothing and says "configured"
kubectl delete -n boutique-c -f chaos/e2b-gray.yaml        # ends it, if it was still on
python3 chaos/inject.py check boutique-c chaos/e2b-gray.yaml
```

The rules a gray failure leaves in the network of each pod, seen by the agent of its node. The agent writes them with its own `iptables`, the legacy one, and the `iptables` of the node doesn't show them:

```sh
docker exec <node> crictl inspect -o go-template --template '{{.info.pid}}' <container-id without containerd://>
kubectl exec -n chaos-mesh <chaos-daemon pod of the node> -- nsenter -t <pid> -n iptables -nvL | grep -A2 'e2b-g'
```

```text
Chain INPUT/e2b-g_c04bc270f965db_ (1 references)
    0     0 DROP       0    --  eth0   *       0.0.0.0/0            0.0.0.0/0            match-set e2b-g_c04bc270f965d_set_tgt src,dst
```

`1 references` is a fault that is on; once over, the chain stays with `0 references`, and does nothing. It goes with the pod, as does the empty `podnetworkchaos` object of each pod that was touched.

## A script, not a Workflow

Chaos Mesh can chain experiments and waits by itself (`Workflow`), or repeat one on a schedule (`Schedule`). Neither is used: their clock starts when the object is created, not when k6 starts to measure, and neither checks any of the above. The pipeline of the experiment will run the same command as here.
