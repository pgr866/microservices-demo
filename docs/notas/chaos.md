# Provoking the faults: Chaos Mesh

The second block of Task 12: the two faults of the campaign, a pod-kill (E2) and a gray failure (E2b), as objects of [Chaos Mesh](https://chaos-mesh.org), and a run that provokes one at its moment and measures from it. Everything was done on the kind cluster on 2026-12-02, with Istio installed as in [`kind/README.md`](../../kind/README.md#istio), and Kyverno for B and D, at 20 page loads a second. The faults provoked are in the [fault catalog](../fault-catalog.md) (39 to 42); the decision on what counts in a gray failure, in [ADR 0007](../adr/0007-cost-of-a-gray-failure.md); the commands, in [`chaos/README.md`](../../chaos/README.md). This note keeps the model, the measurements and what they mean for the experiment.

## What it is

**An experiment as an object.** Chaos Mesh adds its own kinds of objects to the API (each kind, a CustomResourceDefinition): a `PodChaos` kills pods, a `NetworkChaos` breaks their network. An experiment is one of them, a file like a Deployment's, which says what to do, to which pods (a selector of labels) and for how long. Creating the object starts the fault, and deleting it ends it.

**The controller.** A pod that watches those objects, as the Deployment controller watches Deployments. It picks the pods, has the fault done, waits for its duration, has it undone, and writes each step in the status of the object. A pod-kill it does itself: it deletes the pod through the API.

**The agent** (`chaos-daemon`). What can't be done through the API has to be done from the node: a DaemonSet puts a privileged pod on each, which enters the network of another pod and writes a rule of the firewall of the kernel there. The controller asks the agent of the node where the pod is. A pod-kill doesn't need it; a network fault does nothing without it.

**A partition.** The network fault of E2b: two groups of pods drop the packets they send each other. Chaos Mesh always drops them in silence (`DROP`, fixed in its code): the other end isn't refused, it waits. The rule goes on both ends, in the replica against its callers and in each caller against the replica, and matches only each other's addresses, so the probes of the kubelet, which come from the node, pass.

## How far it reaches

A tool that kills pods and enters their network can break anything. What limits it here, and what each limit is worth:

- **Only the namespaces that say so** (`enableFilterNamespace`): the controller picks pods only in a namespace with the annotation `chaos-mesh.org/inject: enabled`, which the overlays of A to D and C′ give their own ([`kustomize/components/chaos`](../../kustomize/components/chaos/kustomization.yaml)). The shop by hand, Prometheus, k6, Istio and `kube-system` don't have it. But it is the controller that keeps to it, not Kubernetes: its ServiceAccount may delete any pod of the cluster and read any Secret (`kubectl auth can-i`), because the chart offers that or a single namespace.
- **The agent only on the nodes of the shop,** the `app` pool: a network fault can't reach Prometheus or k6 even by mistake. It says nothing of a pod-kill.
- **No dashboard.** Its web page launches faults by hand, on a port of every node. The experiments are files in git, and what they did is in their status.
- **Who may create an experiment** is RBAC, as for any object: in kind, the admin; in AKS, the pipeline.

Whoever controls that controller or an agent controls the cluster or the node: it goes to the limitations of the thesis, and Chaos Mesh only exists in a cluster that lives as long as a session.

## E2: the pod-kill

`pod-kill` with a grace period of 0 does what `kubectl delete pod --grace-period=0 --force` did by hand (fault 3), seen next to each other in scenario A: the pod left the API at once, the app got its SIGTERM and exited with 0, and the new pod was ready 3 to 4 s later. Chaos Mesh wrote down the moment it acted to the second in the object, and to the millisecond in the log of its controller, 25 ms before the SIGTERM; the first page of the witness failed 0.1 s after it.

| | New pod ready | The witness served again | Purchases lost |
|---|---|---|---|
| A, twice | 3 s, 4 s | 3.9 s, 4.4 s | 7, 8 |
| B | 5 s | 4.9 s | 10 |
| C | 5 s | 0 s, never noticed | 0 |
| D | 4 s | 0.5 s | 1 |

## E2b: the gray failure

For 90 s, with the proxies giving up on a connection or a call to the catalog after 1 s (fault 20):

- **Kubernetes sees nothing.** The replica stayed ready and in the Service, without a restart, in the eight runs.
- **The circuit breaker does.** In C and D, the proxy of `frontend` marked the replica as failed within 5 s, while Kubernetes had it ready. It gets requests again after 30 s and, as it still fails, is out for longer the next time: the failures come in short bursts, at the start and at each return, and between them the user notices nothing.
- **What calls less is protected later.** Each proxy ejects the replica on its own, after five failures in a row of its own. Those of `checkoutservice` only call the catalog for the orders, and take longer to gather five: 65 of the 79 purchases lost in C and D, in four runs, were lost at the order.
- **Without it, half of the calls fail until the end.** A purchase needs the catalog several times, so most purchases fail, not half.

| | Purchases of the witness that failed, of ~180 in 90 s | Failed requests of the load, of ~7,000 | Served as before, from its end |
|---|---|---|---|
| A, one replica | 100 % | 1,752 | 0 s |
| B, one replica | 100 % | 1,764 | 0 s |
| C′, two, no circuit breaker (twice) | 81 %, 83 % | 721, 738 | 17.2 s, 19.1 s |
| C, two and the circuit breaker (three times) | 8 %, 10 %, 12 % | 30, 28, 38 | 0 s |
| D, the same with the security factor | 13 % | 26 | 0 s |

**A refusal or a silence, to Envoy.** A refused connection fails at once, and counts as a failure. A silence only counts if the proxy gives up before the app that called it: if `frontend` gives up first, the proxy sees a cancelled request, not a failure, and never ejects the replica. The partition is always a silence, so the deadlines of 1 s are what makes E2b measurable.

**What counts as recovery (decided, ADR 0007):** not a time from the fault, which would be the 90 s we chose, but the share of purchases that fail while it is on, and what it leaves behind when it ends. In A and B it runs the same: A against C′ is what a second replica gives, C′ against C what the circuit breaker adds.

## A run with its fault (decided)

`FAULT=chaos/e2-pod-kill.yaml k6/run.sh boutique-a a-1` starts the load and the witness, creates the experiment at minute 2 of the measurement, deletes it and leaves what it cost in `results/<run>/`. The moment is counted from the start of k6 in the pod of the witness: it fell 118.6 to 119.5 s into the measurement in every run.

A script provokes it ([`chaos/inject.py`](../../chaos/inject.py)), not a `Workflow` or a `Schedule` of Chaos Mesh: their clock starts with the object and not with k6, and no one would check what follows. It also checks what can be checked before the load spends minutes on it, and a run whose fault wasn't the one asked for ends with an error. The duration of the gray failure is in its object, and not in the script: if the script dies, the fault still ends.

## How it fails

| Event | What happened | Why |
|---|---|---|
| A label misspelled, or a namespace that isn't open (fault 39) | `created`, and no pod is touched; only `Selected: False` in the status says so | A selector that picks nothing is as valid as any other |
| That experiment, left there (fault 39) | With its namespace open by then, it killed a pod when the controller restarted | It is still to be done, and a controller that starts looks at every object again |
| The agent missing from the nodes of the shop (fault 39) | The DaemonSet 1 of 1; the partition on no pod, and then late, when the agent was back | The controller keeps trying; its duration had been running since it was created |
| The controller without the election of a leader, restarted (fault 40) | Five pods killed in 0.2 s by an experiment of one | It kills first and writes it down later, through its own webhook, not answering yet |
| A gray failure without its target (fault 41) | The probes fail too; out of the Service after ~25 s, and restarted; in C′, 211 failed requests for 721 | The partition is with everyone, the kubelet included |
| The controller gone when the fault should end (fault 42) | The partition on for 165 s instead of 90 | It is the controller that ends it; the rule lives in the network of the pod |
| The agent restarted in the middle (fault 42) | Nothing: it ended on time | The rule was there, and the new agent took it off |
| The same experiment applied twice | `configured`, and no second kill | It is already done; hence `create` |
| A selector with no label | Every pod of a lab namespace killed | No condition is met by every pod |
| The rules of k6 in Prometheus over 90 s of failures | 173 failed pages of the witness, of 180 | Evaluated before k6 had sent its last seconds: now 15 s in the past |

Four lessons come out of it:

1. **`created` is not `done`.** An experiment that does nothing leaves a run with no fault, whose numbers are those of a scenario that recovers at once. It has to be checked in the object, in the pod, and before the analysis.
2. **The tool can be the fault.** A controller that acts before it can write it down, or that isn't there when the fault should end, changes what is measured.
3. **A gray failure is defined by who doesn't see it.** The check isn't whether the cut works, but whether the replica is still ready while it does.
4. **An experiment that isn't deleted is still there.** Before each run, none may be left, whatever its state.

## What it costs

~65 MiB idle in the whole cluster: 40 the controller, on `sistema`, and 10 to 15 each agent. After an hour of runs, up to 90 and 45 MiB, and 0.04 CPU while a partition goes on or off. It fits next to two scenarios under load: the host had 1.9 to 3 GiB available of its 13.6.

Prometheus is what grew: each scenario deployed brings new pods, and with them new series, while the old ones stay in its memory for two or three hours. After eight deployments in two hours it went from 11,000 series to 240,000, and from ~390 MiB to ~1,030, of a limit of 1.5 GiB. The campaign deploys the scenario again for each run.

## The validation in kind

E2 with A and C at once, and with B and D; E2b with A and C, with C and C′, and with B and D. In every run the failures of the witness were the same in its own record, its summary, the rules of k6 and of its proxy, Grafana's queries and the CSV of `observability/export.py`, and those of the load in its summary, Prometheus, Grafana and the CSV (but for the first two of E2b, before the change to the rules of k6, whose curves added up to as much as 4 % less). The seconds from creation to ready of each new pod were the same in the pod, Prometheus, Grafana and the CSV, and the recovery time from the fault, within the second the timestamps allow. The circuit breaker ejected the replica in C and D under E2b, and showed 0 in A, B and C′ and in every E2. No experiment was left after any of them.

## What it means for the experiment

- **H4a and H4b** get both recovery times from an origin that Chaos Mesh wrote down, in every scenario by the same file.
- **H4c** shows by a factor of seven to ten in the purchases lost (81-83 % against 8-12 %), and of about twenty in the failed requests of the load.
- **E2b needs the deadlines of 1 s** of the proxies, at the rate of the campaign too.
- **A run carries one fault:** a second one within a minute would spoil the baseline of its recovery time.

## Pending

- **AKS:** that the agent works on its nodes (their `iptables` and `ipset` modules, the socket of containerd), and that the partition acts on the managed Cilium.
- **The memory of Prometheus** for a session of the campaign, with a scenario deployed for each run: done with Argo CD, by keeping only the series that something reads ([argocd.md](argocd.md)).
- **Argo CD** (Task 13, done) installs the chart with these values. The experiments are never in what it syncs: it would create them again ([argocd.md](argocd.md)).
- **The pipeline of the experiment** (Task 12) launches the campaign, which runs `k6/run.sh` with each fault and repeats a run that doesn't count ([pilot.md](pilot.md)).
- **E3** (Task 12, done): its intruder and its noisy neighbor are pods, not experiments of Chaos Mesh, launched with the same command ([isolation.md](isolation.md)).
