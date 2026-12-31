# The faults of the experiment (Chaos Mesh)

*[Español](README.es.md)*

[Chaos Mesh](https://chaos-mesh.org) provokes the faults of the campaign while the load runs. The intruder and the noisy neighbor aren't here, because they are pods: [`isolation/`](../isolation/README.md).

| File | What it is |
|---|---|
| [`e2-pod-kill.yaml`](e2-pod-kill.yaml) | **E2:** kills one pod of the catalog |
| [`e2b-gray.yaml`](e2b-gray.yaml) | **E2b, a gray failure:** for 90 s, one pod of the catalog doesn't answer those that call it, and Kubernetes sees it as healthy as ever |
| [`inject.py`](inject.py) | Provokes one of the two at its moment, writes down when it was and whether it happened, and deletes it |

## How it works

- **Each fault is an object of the API** (an experiment): **PodChaos** kills pods and **NetworkChaos** cuts the network. The fault begins when the object is created and ends when its duration is up or when it is deleted.
- **Controller:** a pod that watches the experiments. When one appears, it chooses the pods and launches the fault. A pod-kill it does itself; a network cut it hands to the agent of the node.
- **Agent:** a pod on each node of the shop, which runs as root. It gets into the network of the chosen pod, puts a rule in the firewall of the kernel that drops its packets, and takes it away at the end.

### E2, the pod-kill

- **`mode: one`:** one at random. In A and B it is the only one there is; in C and D, one of two.
- **`gracePeriod: 0`:** the pod leaves the API at once, and the kubelet gives it only 2 s to stop, instead of 30.
- **Why kill the pod and not its container:** a dead container is restarted inside the same pod, without going through the admission, and H4b measures precisely what the admission adds to a new pod.
- **Why the catalog:** it is in almost every page, keeps no data and starts in ~1 s, so what is measured is Kubernetes and not how long the service takes.

### E2b, the gray failure

- **A network partition** between a replica of the catalog and those that call it (`frontend`, `checkoutservice` and `recommendationservice`). The packets are dropped in silence: nobody gets a «no», they all wait. That is why [the 1 s deadlines of the proxy](../values/README.md#what-we-decided) are needed.
- **The `target` makes it gray.** Without it, the cut would also reach the probes, Kubernetes would restart it and it would no longer be a gray failure (fault 41).
- **The duration goes in the object:** if the script dies, the fault ends all the same.

## Provoke them

With the scenario up ([`argocd/`](../argocd/README.md#a-scenario)), from the root of the repository:

```sh
FAULT=chaos/e2-pod-kill.yaml k6/run.sh boutique-a a-1     # the load, the witness and the fault at minute 2 of the measurement
FAULT=chaos/e2b-gray.yaml k6/run.sh boutique-c c-1
```

It leaves in `results/<run>/` what happened (`fault.json`) and what it cost (`mttr.json`, from [`k6/mttr.py`](../k6/mttr.py)).

**See it while it happens,** in another terminal:

```sh
kubectl get podchaos,networkchaos -A                                          # the active fault, if there is one
kubectl get pods -n boutique-a -l app=productcatalogservice --watch           # in E2, the pod that dies and the one that is born; in E2b, nothing changes
```

And in Grafana, the dashboard [Recovery (MTTR)](../observability/README.md#grafana).

**By hand, without a load:** with the shop open in the browser you see what a user notices. In A, a few seconds of errors; in C, nothing.

```sh
kubectl port-forward -n boutique-a svc/frontend 8082:80       # http://localhost:8082
kubectl create -n boutique-a -f chaos/e2-pod-kill.yaml        # in another terminal: the fault
kubectl delete -n boutique-a -f chaos/e2-pod-kill.yaml        # and the experiment is deleted
```

Chaos Mesh has a web page to launch faults by hand. Here it is off: they all come from git.

## What inject.py looks at

`kubectl` says `created` for any experiment that is well written, even if it does nothing (fault 39). That is why a run is only valid if:

- the fault **reached its pod** within 15 s;
- after a pod-kill, there is **a new pod ready**;
- a gray failure **ended on time**, and its pod was ready all the while.

If something isn't as it should be, the run ends with `NOT VALID` and the reason, and is repeated. The moment of the fault, from which every recovery time counts, is the one that Chaos Mesh writes in its log, to the millisecond.

## Decisions

- **A script, and not a Workflow of Chaos Mesh:** the fault has to land at minute 2 of what k6 measures, and the Workflow counts from when it is created, not from when k6 starts.
- **It only touches the namespaces with the annotation of the component [`chaos`](../kustomize/components/chaos/kustomization.yaml),** and its agent is only on the nodes of the shop.
- **It is a limitation:** that filter is respected by the controller itself, not enforced by Kubernetes, and its account can delete any pod. It is accepted in a cluster that lasts one session, not in one of production.
- **Argo CD installs Chaos Mesh, but never an experiment:** it would create it again each time that it was deleted.

The measurements, in the [note](../docs/notes/chaos.md); how it goes wrong without a word, in the [catalog](../docs/fault-catalog.md) (39 to 42).
