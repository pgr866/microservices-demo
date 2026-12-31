# Fault catalog

Each fault is provoked on purpose in the kind cluster, diagnosed and written down: how it was caused, what the user saw, the signals that give it away, and how it was fixed. The catalog grows with each block of Task 4, and of Tasks 8, 10, 12, 13 and 14 (the [pilot](notes/pilot.md) of the campaign among them). Only two or three of these faults go into the measurement campaign; the rest are qualitative analysis for the thesis.

The pod `watch`, the background load, the pods and patches of the labs and the recipes of `kind/README.md` were deleted on 2026-12-22, once the faults were measured: the links and the commands that name `kind/lab/`, `kind/watch` or `kind/load` are those of [the last commit that has them](https://github.com/pgr866/microservices-demo/tree/e6da8edb/kind).

"The user" is the [`watch`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#watch-the-shop) pod, which loads a product page ten times a second; in faults 35 to 42, 49 to 52, 57 and 58, the witness of k6 ([`k6/witness.js`](../k6/witness.js)), a new user who buys a product every 0.5 s. Times are from the cluster of 2026-11-27 (faults 1 to 4), 2026-11-28 (5 to 13) 2026-11-29 (14 and 15, and what the resilience block added to faults 2, 3, 7 and 10) and 2026-11-30 (16 to 18, and what the security block added to faults 3 and 6; 19 and 20, and what the mesh block added to faults 3, 4, 13, 14, 15 and 17, with the Istio sidecar in every pod of the shop) and 2026-12-01 (21 to 24, and what the security block of the mesh added to faults 3 and 16; 25 to 27, Kustomize on the base of Task 8, and what it added to fault 5; 28 to 31, the scenarios of Task 8, each in the namespace of its overlay; 32 to 34, the node pools and Prometheus of Task 14, with the cluster in pools: one worker for `sistema`, one for `carga` and two for `app`; 35 to 38, the load of Task 12 with [k6](../k6/README.md), and what it added to fault 33) 2026-12-02 (39 to 42, the faults of Task 12 with [Chaos Mesh](../chaos/README.md), and what it added to faults 3, 15, 20, 32 and 34; 43 to 48, [Argo CD](../argocd/README.md) in Task 13, and what it added to fault 31) and 2026-12-03 (49 to 52, the [isolation](../isolation/README.md) of Task 12, and what it added to faults 6, 8 and 34; 53 to 58, the [pilot](../campaign/README.md) of Task 12, into 2026-12-04) and 2026-12-05 (59 and 60, from the [first Azure session](notes/azure-session.md#the-first-session), seen in AKS and provoked in kind) and 2026-12-17 (65, the [CD with the cluster](notes/cd.md#the-cd-with-the-cluster); 66, the [pipeline that creates and destroys](notes/terraform.md#the-pipeline-that-creates-and-destroys), on a kind of its own; 67, the [analysis](notes/analysis.md) of the campaign, with no cluster) and 2026-12-18 (68 and 69, the [pipeline of the experiment](notes/experiment.md), repeating the short plan and rehearsing it in a machine of GitHub; 70 to 72, the [demo of the autoscaler](notes/autoscaling.md), in scenario D with metrics-server) and 2026-12-29 (73 to 75, from the [second Azure session](notes/azure-session.md#the-second-session)): one replica per service unless said otherwise, the shop deployed by hand from plain manifests with requests and limits, which [`kustomize/`](../kustomize/README.md) replaced. In faults 5 to 8, a background load of 20 or 50 page loads a second ([`kind/load/`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#load-the-shop)) runs meanwhile, and the user's latency is the median (p50) and 95th percentile (p95) of its requests, every 10 s; in faults 9 to 13, the user alone; in 14 to 24, 27, 28, 29, 31, 33, 34, 41 to 44, 48 and 50 to 52, again a load of 20 page loads a second. "Failed pages" are those `frontend` logged as errors, the user's and the load's.

| # | Fault | Block | Status |
|---|---|---|---|
| 1 | [CrashLoopBackOff](#1-crashloopbackoff) | Workloads | Done |
| 2 | [Misconfigured probe](#2-misconfigured-probe) | Workloads | Done |
| 3 | [Forced pod kill](#3-forced-pod-kill) | Workloads | Done |
| 4 | [gRPC reconnect backoff](#4-grpc-reconnect-backoff) | Workloads | Done |
| 5 | [`OOMKilled`](#5-oomkilled) | Resources | Done |
| 6 | [`Pending` for resources or quota](#6-pending-for-resources-or-quota) | Resources | Done |
| 7 | [CPU throttling](#7-cpu-throttling) | Resources | Done |
| 8 | [Noisy neighbor](#8-noisy-neighbor) | Resources | Done |
| 9 | [`drain` of a node, with and without PDB](#9-drain-of-a-node-with-and-without-pdb) | Scheduling | Done |
| 10 | [Placement rule that can't be met](#10-placement-rule-that-cant-be-met) | Scheduling | Done |
| 11 | [A node that hangs](#11-a-node-that-hangs) | Scheduling | Done |
| 12 | [DNS failure](#12-dns-failure) | Network | Done |
| 13 | [NetworkPolicy that blocks by mistake](#13-networkpolicy-that-blocks-by-mistake) | Network, mesh | Done; the shop's policies with the mesh, fault 22 |
| 14 | [Unbalanced gRPC replicas without the mesh](#14-unbalanced-grpc-replicas-without-the-mesh) | Resilience, mesh | Done; the mesh balances each request |
| 15 | [Gray failure: a `Ready` replica that doesn't serve](#15-gray-failure-a-ready-replica-that-doesnt-serve) | Resilience, mesh | Done; with Chaos Mesh, also 41 |
| 16 | [A Role that is too wide](#16-a-role-that-is-too-wide) | Security | Done |
| 17 | [Pod Security Admission rejects the pods of a Deployment](#17-pod-security-admission-rejects-the-pods-of-a-deployment) | Security | Done |
| 18 | [The policy engine is down](#18-the-policy-engine-is-down) | Security | Done; `verifyImages`, faults 61 and 62 |
| 19 | [Retries that hide a failing replica](#19-retries-that-hide-a-failing-replica) | Mesh | Done |
| 20 | [The proxy only counts what it gives up on](#20-the-proxy-only-counts-what-it-gives-up-on) | Mesh | Done; at the rate of the campaign, in AKS |
| 21 | [The sidecar refused by the admission](#21-the-sidecar-refused-by-the-admission) | Mesh with security | Done |
| 22 | [The proxy cut off from `istiod`](#22-the-proxy-cut-off-from-istiod) | Mesh with security | Done; the rule for Prometheus, fault 33 |
| 23 | [A DestinationRule that turns mTLS off](#23-a-destinationrule-that-turns-mtls-off) | Mesh with security | Done |
| 24 | [An AuthorizationPolicy that blocks by mistake](#24-an-authorizationpolicy-that-blocks-by-mistake) | Mesh with security | Done |
| 25 | [An image entry that matches nothing](#25-an-image-entry-that-matches-nothing) | Kustomize | Done |
| 26 | [A patch that misses its target](#26-a-patch-that-misses-its-target) | Kustomize | Done |
| 27 | [A label added to the selectors](#27-a-label-added-to-the-selectors) | Kustomize | Done |
| 28 | [A name inside an object that the namespace doesn't reach](#28-a-name-inside-an-object-that-the-namespace-doesnt-reach) | Scenarios | Done |
| 29 | [A service left out of the requests and limits](#29-a-service-left-out-of-the-requests-and-limits) | Scenarios | Done |
| 30 | [Two replicas of the carts' database](#30-two-replicas-of-the-carts-database) | Scenarios | Done |
| 31 | [A field that leaves git and stays in the cluster](#31-a-field-that-leaves-git-and-stays-in-the-cluster) | Scenarios | Done; with Argo CD, also 43 |
| 32 | [A pod that tolerates a pool but isn't sent there](#32-a-pod-that-tolerates-a-pool-but-isnt-sent-there) | Observability | Done; the agent of Chaos Mesh, in fault 39; that of the images of the campaign, in fault 56 |
| 33 | [A target Prometheus can't read](#33-a-target-prometheus-cant-read) | Observability | Done; k6 in its own namespace, in Task 12 (done) |
| 34 | [A query that comes back empty or too low](#34-a-query-that-comes-back-empty-or-too-low) | Observability | Done |
| 35 | [A load with fixed users that misses the worst moments](#35-a-load-with-fixed-users-that-misses-the-worst-moments) | Load | Done |
| 36 | [The load generator as the bottleneck](#36-the-load-generator-as-the-bottleneck) | Load | Done; its resources at the rate of the campaign, in AKS |
| 37 | [A percentile of k6 that Prometheus can't add up](#37-a-percentile-of-k6-that-prometheus-cant-add-up) | Load | Done |
| 38 | [The shop saturated by one thread of a proxy](#38-the-shop-saturated-by-one-thread-of-a-proxy) | Load | Done; what saturates in AKS, in its calibration |
| 39 | [An experiment that reaches no pod](#39-an-experiment-that-reaches-no-pod) | Chaos Mesh | Done |
| 40 | [One experiment, five pods killed](#40-one-experiment-five-pods-killed) | Chaos Mesh | Done |
| 41 | [A gray failure that Kubernetes sees](#41-a-gray-failure-that-kubernetes-sees) | Chaos Mesh | Done |
| 42 | [A fault that stays on after its end](#42-a-fault-that-stays-on-after-its-end) | Chaos Mesh | Done |
| 43 | [Synced and healthy, with the shop down](#43-synced-and-healthy-with-the-shop-down) | Argo CD | Done |
| 44 | [A bad commit](#44-a-bad-commit) | Argo CD | Done |
| 45 | [A tool that is never the same twice](#45-a-tool-that-is-never-the-same-twice) | Argo CD | Done |
| 46 | [A scenario that leaves the list](#46-a-scenario-that-leaves-the-list) | Argo CD | Done |
| 47 | [A script applied by hand that git puts back](#47-a-script-applied-by-hand-that-git-puts-back) | Argo CD | Done |
| 48 | [A scenario deployed before the mesh](#48-a-scenario-deployed-before-the-mesh) | Argo CD | Done |
| 49 | [An intruder that no one stopped](#49-an-intruder-that-no-one-stopped) | Isolation | Done |
| 50 | [A noisy neighbor that bothers no one](#50-a-noisy-neighbor-that-bothers-no-one) | Isolation | Done |
| 51 | [A noisy neighbor that isn't let in](#51-a-noisy-neighbor-that-isnt-let-in) | Isolation | Done |
| 52 | [A noisy neighbor outside the cluster](#52-a-noisy-neighbor-outside-the-cluster) | Isolation | Done; only in kind |
| 53 | [A load that goes on without its run](#53-a-load-that-goes-on-without-its-run) | Pilot | Done |
| 54 | [A run that nobody misses, and one that is another's](#54-a-run-that-nobody-misses-and-one-that-is-anothers) | Pilot | Done |
| 55 | [A good run repeated because of whoever reads it](#55-a-good-run-repeated-because-of-whoever-reads-it) | Pilot | Done |
| 56 | [An image that isn't on every node](#56-an-image-that-isnt-on-every-node) | Pilot | Done |
| 57 | [A service that stops after its ten thousandth call](#57-a-service-that-stops-after-its-ten-thousandth-call) | Pilot | Done; its limit, in Task 8 |
| 58 | [A limit taken for the cost of the security](#58-a-limit-taken-for-the-cost-of-the-security) | Pilot | Done; the limits of the campaign, in Task 8 |
| 59 | [A counter read from two places](#59-a-counter-read-from-two-places) | First Azure session | Done |
| 60 | [What a pod reserves isn't the sum of its containers](#60-what-a-pod-reserves-isnt-the-sum-of-its-containers) | First Azure session | Done |
| 61 | [A signature asked of only some images](#61-a-signature-asked-of-only-some-images) | CD | Done |
| 62 | [A slow «yes» that becomes a «no»](#62-a-slow-yes-that-becomes-a-no) | CD | Done; its time in B and D, in the next branch |
| 63 | [A package that refuses the copy that creates it](#63-a-package-that-refuses-the-copy-that-creates-it) | CD | Done |
| 64 | [An entrance ill until production is up](#64-an-entrance-ill-until-production-is-up) | CD | Done |
| 65 | [A session that goes on reading the branch before](#65-a-session-that-goes-on-reading-the-branch-before) | CD | Done |
| 66 | [A hook that fails says only its name](#66-a-hook-that-fails-says-only-its-name) | Pipeline of the infrastructure | Done |
| 67 | [An interval that covers less than it says](#67-an-interval-that-covers-less-than-it-says) | Analysis | Done |
| 68 | [An empty list taken for none](#68-an-empty-list-taken-for-none) | Pipeline of the experiment | Done |
| 69 | [A command that isn't there passes nothing on](#69-a-command-that-isnt-there-passes-nothing-on) | Pipeline of the experiment | Done |
| 70 | [An autoscaler with nothing to read](#70-an-autoscaler-with-nothing-to-read) | Autoscaler | Done |
| 71 | [An autoscaler that reads the proxy, or nothing](#71-an-autoscaler-that-reads-the-proxy-or-nothing) | Autoscaler | Done |
| 72 | [Argo CD and the autoscaler fight over the pods](#72-argo-cd-and-the-autoscaler-fight-over-the-pods) | Autoscaler | Done |
| 73 | [A webhook that Azure and Argo CD both write, and the policies that never arrive](#73-a-webhook-that-azure-and-argo-cd-both-write-and-the-policies-that-never-arrive) | Azure | Done |
| 74 | [An image signed too many times](#74-an-image-signed-too-many-times) | Azure | Done |
| 75 | [A shop that hangs for longer than its own deadline](#75-a-shop-that-hangs-for-longer-than-its-own-deadline) | Azure | Done |

## 1. CrashLoopBackOff

**Provoked:** `frontend` without one of the addresses it needs, so it exits at start.

```sh
kubectl set env deployment/frontend -n boutique CHECKOUT_SERVICE_ADDR-
```

**What the user saw:** nothing. The change is a rollout, and with one replica the old pod stays until the new one is ready, which never happens. The rollout gets stuck, and `kubectl rollout status` fails once `progressDeadlineSeconds` (600 s) runs out. The shop goes down only if the old pod goes too (deleted, or its node lost) while the new version crashes.

**Signals:**

- `STATUS` `CrashLoopBackOff` and `RESTARTS` going up; `Last State: Terminated`, `Reason: Error`, `Exit Code: 1`.
- Between restarts the kubelet waits 10, 20, 40, 80 and 160 s, then 5 min each time (measured: restarts at 19:03:53, 19:04:04, 19:04:31, 19:05:26, 19:06:48 and 19:09:32, then `back-off 5m0s`). The wait resets once the container runs 10 min without failing.

**Diagnosis:** `describe` says what happens, and the logs of the container that died say why:

```sh
kubectl describe pod <pod> -n boutique             # Last State, Exit Code, BackOff events
kubectl logs <pod> -n boutique --previous          # environment variable "CHECKOUT_SERVICE_ADDR" not set
```

The exit code tells who stopped the container: 1 (or another small number) is the app failing; 143 is SIGTERM and 137 is SIGKILL, from the kubelet (a failed liveness probe, the end of the grace period) or, for 137, from the kernel (memory over the limit).

**Fix:** `kubectl rollout undo`, or `kubectl replace -f` with the manifest of the repo. The user saw nothing either: the old ReplicaSet already had its pod.

## 2. Misconfigured probe

A probe asks the container a question at an interval: the **readiness** probe decides whether it gets traffic, the **liveness** probe whether the kubelet restarts it, and the **startup** probe holds the other two until the app has started. The same mistake, a wrong port, does very different things depending on the probe:

| Provoked | What Kubernetes did | What the user saw |
|---|---|---|
| Liveness of `productcatalogservice` on port 3551 instead of 3550 | Rollout "successfully rolled out" in 1 s: readiness was fine. Then it killed the healthy container every ~30 s (3 failures × 10 s), and after 4 restarts went into `CrashLoopBackOff` | 503 for 1.0 to 2.8 s at each kill, then 68.4 s in a row with the 40 s back-off, and longer each time |
| Readiness of `productcatalogservice` on port 3551 | Pod `Running` but `0/1`, no restarts, `ready=false` in its EndpointSlice, rollout stuck | Nothing: the old pod kept serving |
| Liveness of `adservice` with no delay, every 2 s and restart at the first failure | The JVM needs ~7 s to listen and was killed at 2-3 s: 3 restarts in 20 s, then `CrashLoopBackOff` of an app with nothing wrong | Nothing here (the ad is optional and the old pod kept serving); on a service of the critical path, an outage |

```sh
kubectl patch deployment productcatalogservice -n boutique \
  -p '{"spec":{"template":{"spec":{"containers":[{"name":"server","livenessProbe":{"grpc":{"port":3551}}}]}}}}'
```

**The trap:** a successful rollout only means that the new pods got ready once. A wrong liveness probe shows up afterwards, as restarts.

**Signals:**

- Events `Liveness probe failed: timeout: failed to connect service "10.244.2.33:3551" within 1s` (the wrong port is in the message) and `Container server failed liveness probe, will be restarted`.
- The restart is in place: same pod, same IP, `RESTARTS` going up. Each one cost the user 1.0 or 2.6-2.8 s: `frontend`'s gRPC client tried to reconnect while the container was restarting, was refused, and waited 1 s, then 1.6 s more, before trying again (fault 4).
- For `adservice`, `logs --previous` is empty (killed before it wrote a line) and the exit code is 143: the kubelet stopped it, the app didn't fail.

**Fix:** the right port, and for a slow start a startup probe instead of a long `initialDelaySeconds`. With `startupProbe` (gRPC every 2 s, up to 30 failures, so 60 s to start) in front of the same aggressive liveness probe, `adservice` started with no restarts. It still took 25 s to get ready, though it listened at 7 s: its readiness probe waits 20 s before the first check and then checks every 15 s. Until a pod is marked ready it gets no traffic, even if it could already serve, and that adds to the recovery time when it replaces a pod that died (fault 3; probe review, Task 9).

**The startup probe on a restart** (resilience block, with 20 page loads a second): one replica killed as E2 will, with the probes the manifests had then (before the fix below) and with a startup probe every second in place of the initial delays ([`kind/lab/startup-<service>.yaml`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#probes-on-a-restart)):

| Service | Ready after the kill | With the startup probe | The user without it, after the kill | With the startup probe |
|---|---|---|---|---|
| `cartservice` | 31.1-31.2 s | 5.4-6.2 s | 503 for 42.4-43.7 s | 503 for 8.4-9.8 s |
| `adservice` | 31.0-31.2 s | 9.1-9.6 s | Nothing (the ad is optional) | Nothing |
| `frontend` | 11.1-11.4 s | 1.1-1.6 s | No answer for 11.5-12.4 s | For 2.1-2.6 s |
| `currencyservice` | 11.3-11.8 s | 2.9-3.7 s | 503 for 14.8-18.2 s | 503 for 5.1-5.3 s |

The startup probe fails while the app starts (`connection refused`, then timeouts), which is its job, and the readiness probe passes right after it. `currencyservice` has no initial delay: Node.js listens ~2 s after the start, so its first readiness check fails and the next one comes 10 s later. The user waits longer than the pod for the reconnect backoff (fault 4), which grows with the outage.

**A right probe that is too tight: `cartservice`.** Nothing provoked: its probes used the default `timeoutSeconds: 1`, and the first health check after a start fails with `Liveness probe failed: timeout: health rpc did not complete within 1s`. The app listens 4 s after it starts, but .NET compiles the code of a call the first time it runs, and the CPU limit of 300m holds it back. It doesn't restart, since the liveness probe needs 3 failures in a row and the second one passes, but there is a single failure of margin. With a higher limit the failure goes away:

| CPU limit | First liveness check failed | CPU periods throttled in the first ~40 s |
|---|---|---|
| 300m (the manifest) | 6 of 6 starts | 41-64 % |
| 1 CPU | 0 of 3 starts | 7-10 % |

Even with 1 CPU the first check took 0.5 to 1 s. The kubelet's probe metrics give the time of each check (failed ones aren't in the histogram, only in the counter):

```sh
kubectl get --raw /api/v1/nodes/<node>/proxy/metrics/probes | grep 'pod="<pod>"'    # prober_probe_duration_seconds, prober_probe_total
kubectl get --raw /api/v1/nodes/<node>/proxy/metrics/cadvisor | grep 'pod="<pod>"' | grep cfs_   # throttled periods
```

In the experiment, only scenarios B and D set limits on the containers of the app, so only there would a cold start come this close to a restart. Under load, the same start also slows down the first requests of the user to 1.5 s (fault 7).

Under load (resilience block), the first readiness check of `cartservice` failed too. Two fixes, measured on `cartservice` with its limit of 300m:

| Probes of `cartservice` | First checks | Ready after the kill | The user |
|---|---|---|---|
| The manifests (`timeoutSeconds: 1`) | Liveness and readiness failed (2 of 2) | 31.1-31.2 s | 503 for 42.4-43.7 s |
| Liveness with `timeoutSeconds: 3` | Liveness passed (3 of 3; the first took ~1.5-2 s), readiness failed | 30.0-30.8 s | 503 for 43.6-47.1 s |
| Both with `timeoutSeconds: 3` | Both passed (2 of 2) | 22.1-22.2 s | 503 for 25.9-26.0 s |
| A startup probe | Neither failed: the startup probe absorbs the cold start (4-5 failures while it starts) | 5.4-6.2 s | 503 for 8.4-9.8 s |

A longer timeout fixes the margin of the probe and leaves the recovery as it is; the startup probe fixes the margin and shortens the recovery.

`adservice` has the same margin. Under load its first liveness check failed in 4 of 4 starts, with the JVM held back by its limit of 300m: the probe metrics give it just over 1 s. With `timeoutSeconds: 3` on both probes, no check failed in 3 of 3 starts, and it was ready after the same 31 s.

**Fix:** `timeoutSeconds: 3` on both probes of `cartservice` and `adservice`, in the base: the same in the four scenarios, since only B and D have limits and the fix changes nothing where there are none ([Task 9](platform.md#task-9-probes-and-autoscaling)). It is there since 2026-11-29, and the first start of each with it, under load, failed no check. The startup probe goes in the resilience component.

## 3. Forced pod kill

E2 will kill a pod the way Chaos Mesh does, deleting it with no grace period. Here it is next to a normal delete and a crash, on `productcatalogservice` (Go, one replica), and on `frontend`:

| How | What the app got | Recovery | The user saw |
|---|---|---|---|
| `kubectl delete pod` | SIGTERM: it drained and exited with 0 in under 0.5 s | New pod, ready in ~1 s | 503 for 2.6 s, 2.4 s |
| `kubectl delete pod --grace-period=0 --force` | SIGTERM as well, exit code 0 | New pod, ready in ~1 s | 503 for 2.7 s, 1.0 s |
| `kill -9` of the process, from the node | Nothing: exit code 137 | The same pod restarted its container in 0.6 s, same IP | 503 for 1.0 s |
| `kubectl delete pod` of `frontend` | SIGTERM | New pod, ready in 12 s (`initialDelaySeconds: 10` of its readiness probe) | No answer for 12.0 s, 11.3 s |

```sh
kubectl delete pod <pod> -n boutique --grace-period=0 --force
docker exec <node> crictl inspect -o go-template --template '{{.info.pid}}' <container-id>   # then: docker exec <node> kill -9 <pid>
```

**`--grace-period=0` is not a SIGKILL.** It removes the pod from the API at once, without waiting for the kubelet, so the ReplicaSet creates the new pod at once too. On the node, though, the kubelet still sends SIGTERM and gives the process a short grace period (2 s here) before SIGKILL. Our services drain in milliseconds, so for them it is the same as a normal delete. A crash the app doesn't see coming is a SIGKILL of the process (Chaos Mesh's `container-kill`), and Kubernetes recovers from it in another way: the same pod restarts its container, with no new pod and no new IP.

**The user waits longer than Kubernetes.** The new pod was ready in ~1 s, but the user got errors for 1.0 or 2.6 s: the steps of the reconnect backoff of `frontend`'s gRPC client (1 s, then 1.6 s more; fault 4). The two recovery times of the experiment, until the pod is ready and until the user is served, already differ here.

**The old pod closes too early.** On SIGTERM the app stops listening at once, while for a few milliseconds Cilium still sends it new connections, which are refused. That is why 4 of 5 rollouts cost the user 1.0 s of 503, though the new pod was already ready. A `preStop` pause keeps the old pod serving while it is taken out of the Service (`lifecycle.preStop.sleep.seconds: 5`, with 30 s of grace):

| With the pause | The user saw |
|---|---|
| Rollout | Nothing (2 of 2) |
| `kubectl delete pod`, with one replica | Nothing (2 of 2): the old pod served during the pause while the new one got ready |
| `--grace-period=0 --force` | One request failed after 1.2-1.7 s (2 of 2). The kubelet cut the pause after ~1 s, sent SIGTERM, and SIGKILL 2 s later (exit code 137): the app didn't finish draining in time |

The pause belongs to the resilience factor (C and D); a forced kill skips it, which is what E2 wants.

**`terminationGracePeriodSeconds`:** seven services had 5 s. The apps stop in milliseconds, so 5 s cut nothing here, but it left no room: the code waits up to 10 s for calls in flight, sized for the 30 s default, and a `preStop` pause counts within the grace period. The manifests now leave the 30 s default in the ten services. It is a limit, not a wait, so it delays nothing.

**With the resilience factor** (resilience block, 20 page loads a second): the kill of E2, by hand, with one replica and with two ([`resilience.yaml`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/lab/resilience.yaml) and [`pdb-shop.yaml`](../kustomize/components/resilience/pdb-shop.yaml): spread, PDB and `preStop` pause), killing the replica the watch's `frontend` used. The ready time is the same with one replica or two:

| Kill | Pod ready | The user, one replica | The user, two replicas |
|---|---|---|---|
| pod-kill (`--grace-period=0 --force`), `productcatalogservice` | 0.1-1.1 s | 503 for 2.3-2.8 s (3 of 3) | One failed request in 1 of 3, nothing in 2; 0-2 failed pages per kill |
| pod-kill, `currencyservice` | 11.1-11.8 s | 503 for 14.8-18.2 s (3 of 3) | One failed request in 1 of 3, nothing in 2; 1-2 failed pages |
| container-kill (`kill -9`), the first of the container, `productcatalogservice` | 0.3-0.7 s | 503 for 1.0 s | 503 for 1.0 s in 1 of 3, nothing in 2; 0-31 failed pages |
| container-kill, `currencyservice` | 11.3-11.4 s | 503 for 17.6 s | 503 for 2.9 s in 1 of 3, nothing in 2; 0-52 failed pages |

- **With one replica the two recovery times part,** as in fault 4: the user waits the reconnect backoff after the pod is ready, 1.6-2 s for the catalog, 3-7 s for the currency. With two, the user is served all along, and the time until the pod is ready no longer reaches them.
- **A crash costs more than a pod-kill with two replicas.** Its container's connections are reset by the kernel at once, while the pod is still ready in the Service for a moment: some reconnects land on it and are refused. A pod-kill leaves the API first, and the app gets SIGTERM.
- **A crash depends on the last one.** Killed again within 10 min, the container waits for the back-off of fault 1 before it starts: `productcatalogservice` ready after 10.4 s, then 22.4 s (503 for 14.2 s, then 27.0 s); `currencyservice` after 21.5 s, then 34.5 s (503 for 25.4 s, then 40.9 s). A pod-kill always starts a new pod, with no history.

**With the security factor** (security block): the same pod-kill of `productcatalogservice`, a pod picked at random, six times in each scenario. The admission added ~10-15 ms to the creation of the new pod (in the API 97-117 ms after the kill, against 85-98 ms without it), and nothing that the user saw: with one replica, 503 for 0.9-2.7 s in 6 of 6 without security, and for 2.0-2.7 s in 4 of 6 with it, nothing in the other 2. Whether there was a 503 at all depended on whether the old pod stopped before the new one was ready (~0.8-1.8 s), not on the admission. With two replicas, at most one failed request, with or without security. The steps of the admission are in the [security note](notes/security.md).

**Java exits with 143.** `adservice` ends with exit code 143 on every stop, also when its shutdown finishes cleanly: it is what the JVM returns after SIGTERM. While the old pod is removed, `kubectl get pods` shows it as `Error`, which is not a failure.

**With the mesh** (mesh block): the same pod-kill of `productcatalogservice`, with the Istio sidecar in every pod, three times each.

| | New pod ready | The user saw |
|---|---|---|
| One replica | ~3 s after the kill: the proxy started 1-2 s after the pod was created, and the app 1-2 s after the proxy | 503 for 2.8-3.5 s, served again within half a second of the pod being ready |
| Two replicas (the resilience factor) | The same | Nothing: 0 failed pages in 3 of 3 |
| Rollout, two replicas | | Nothing: 0 failed pages in 2 of 2 |

- **The two recovery times meet.** Without the mesh, the user waited the reconnect backoff after the pod was ready (fault 4); with it, `frontend` talks to its own proxy, which sends each request to a ready pod as soon as there is one. What the mesh adds instead is the start of the proxy, before the app: ~2 s more until the new pod is ready, the same in the four scenarios.
- **The proxy stops after the app.** On a delete, the proxy started draining at once (its own `preStop`), the app kept serving through its 5 s pause and stopped, and the kubelet stopped the proxy 50 ms after the app had exited (native sidecar). With two replicas, the proxy of `frontend` stopped sending requests to the pod as soon as it left the API, so no request was lost.

**With the mesh and the security factor** (security block of the mesh): the same pod-kill, five times with one replica in A (the mesh alone) and in B (the mesh, Pod Security Admission, Kyverno, the quota, the NetworkPolicies, `STRICT` and the `AuthorizationPolicy`), three times with two replicas in D. The new pod was ready 3.2-4.7 s after the kill in the three; the user saw 503 for 3.5-4.3 s in A and 3.0-4.5 s in B, and nothing in D, where the load lost one page in 2 of 3 kills (a call in flight to the dead pod, cut at the deadline of 1 s). The injection of the proxy added ~20 ms to the creation of the pod in every scenario, and security ~20 ms more in B ([mesh with security note](notes/mesh-security.md)).

**With Chaos Mesh** (its block): the `pod-kill` of [`e2-pod-kill.yaml`](../chaos/e2-pod-kill.yaml) next to the same kill by hand, in scenario A. The same in both: the pod gone from the API within 20 ms, `shutting down` in the log of the app at the same moment, exit code 0, and the new pod ready 2.7 and 4.1 s later. The controller of Chaos Mesh deletes the pod through the API, so it needs no agent on the node. In a run of the campaign, the witness was served again 3.9 and 4.4 s after the kill in A, 4.9 s in B, and lost one purchase in D and none in C ([chaos note](notes/chaos.md)).

## 4. gRPC reconnect backoff

**Provoked:** `cartservice` scaled to 0 and, a while later, back to 1.

```sh
kubectl scale deployment/cartservice -n boutique --replicas=0
kubectl scale deployment/cartservice -n boutique --replicas=1
```

| `cartservice` gone for | Pod ready after scaling up | User served again, after the pod was ready | 503 in total |
|---|---|---|---|
| 26 s | 22 s | 18.8 s later | 66.9 s |
| 210 s | 22 s | 40.4 s later | 271.8 s |
| ~3.5 min (hand deploy, Task 4) | | 1-2 min later | |

**Why:** `frontend` keeps one gRPC connection per service, to its ClusterIP. With no pod behind it, Cilium refuses the connection (`dial tcp 10.96.136.193:7070: connect: connection refused`). After each failed attempt the client waits longer before the next one (1 s, then 1.6 times more each time, with some randomness, up to 120 s: the gRPC defaults, which no service changes), and in between every call fails at once with the last error, without trying. When the pod comes back, no one tries again until the current wait runs out, so the longer the outage, the longer the errors last after it: up to 2 min with the service up. The same backoff, at its first steps, is behind the 1.0 and 2.6 s of faults 2 and 3: one or two refused attempts.

**Signals:** the pod is ready and its logs show no requests, while `frontend` keeps logging `Unavailable` with `connection refused` to the ClusterIP. Kubernetes counts the service as recovered; the user doesn't.

**What changes it:**

- Two replicas (the resilience factor): a single dead pod no longer leaves the Service empty.
- The mesh: the app connects to its own sidecar, which always accepts. To check in the mesh block.
- Not the code: the clients could shorten the backoff (`grpc.WithConnectParams`), but the services are frozen, and the experiment measures the defaults.

For the experiment, this backoff is the gap between its two recovery times, until the pod is ready and until the user is served. The pod took 22 s to get ready while it listened after ~4 s: `initialDelaySeconds: 15` of its readiness probe and then a check every 10 s (probe review, Task 9).

**With the mesh** (mesh block), the same scale to 0 and back: the user was served again in the same second the new pod was ready, after 30 s and after 2 min without `cartservice` (18.8 s and 40.4 s later without the mesh). `frontend` keeps its connection to its own proxy, which never refuses it: with no pod behind the Service, the proxy answers each call at once with `Unavailable: no healthy upstream`, and sends the next one to the new pod as soon as it is ready. The reconnect backoff no longer reaches the user.

## 5. OOMKilled

**Provoked:** `redis-cart` filled with fake carts until it went over its memory limit of 256Mi. Unless told, Redis has no memory limit of its own (`maxmemory 0`), and it saves a snapshot to `/data`, an `emptyDir`, every so many writes.

```sh
kubectl apply -n lab -f kind/lab/redis-fill.yaml       # 1000 carts of 1 KB at a time, ~5 MB a second
kubectl logs -f -n lab redis-fill
kubectl delete -n lab -f kind/lab/redis-fill.yaml
```

**What the user saw**, with 50 page loads a second in the background:

| | The user saw |
|---|---|
| Redis growing from 25 to 235 MB in 45 s | p95 up to 200 ms, slowest 400 ms |
| Killed at ~235 MB of data, restarted at once in the same pod | 503 for 5.1 s |
| Killed again 28 s later, since the filler was still writing | 503 for 18.5 s: the kubelet waited 14 s before starting it again |

A container that keeps dying waits longer each time before it starts again, the same back-off as `CrashLoopBackOff` (fault 1).

**Signals:**

- `kubectl describe pod`: `Last State: Terminated`, `Reason: OOMKilled`, `Exit Code: 137`, and `RESTARTS` going up. Same pod, same IP.
- The kernel log of the node: `oom-kill:constraint=CONSTRAINT_MEMCG` and `Memory cgroup out of memory: Killed process 336216 (redis-server) total-vm:360044kB, anon-rss:260396kB`. `CONSTRAINT_MEMCG` means the limit of the container, not the node running out of memory.
- Before the kill, the container slows down: close to the limit, the kernel takes back pages of its file cache and code on each allocation. In a first try, a batch of writes that had taken 4 s took 1 min 39 s at 255 of 256 MiB, and a `kubectl exec` into the container was killed itself (`signal: killed (possibly OOM-killed)`): what runs in a container counts in its memory.

```sh
kubectl describe pod <pod> -n boutique             # Last State, Reason, Exit Code
docker exec <node> dmesg | grep -i oom             # the kernel's side
```

**The data.** Redis came back with the last snapshot in its `emptyDir`, which survives a restart of the container (not a new pod). In the first try it was 5 minutes old (`RDB age 323 seconds`, 20 003 carts of ~200 000): every cart changed since was lost, and a user would see an old cart, not an error. The process writing a newer snapshot died with Redis, since the kernel kills the whole container, and left a 10 MB `temp-*.rdb` on the volume.

**While Redis hung** (that first try, where large Lua scripts also blocked it): `frontend` gave up on `cartservice` at its 5 s deadline (504); `cartservice` answered `Unavailable` at once once its Redis client gave up the connection (503, `No connection is active/available`); and one 429, when `cartservice` reset calls with `ENHANCE_YOUR_CALM` as `frontend` cancelled many at the same moment, most likely Kestrel's guard against floods of cancelled streams. `frontend` translates that `ResourceExhausted` into "too many requests", for something the user didn't do.

**Redis frozen on purpose, with and without the mesh** (Task 8, to decide on the limit of gRPC streams). `redis-server` stopped for 60 s with a signal from its node ([freeze a pod](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#freeze-a-pod)), at 50 page loads a second. The kernel still takes its connections, so its probes pass and the pod stays ready, as in a Redis that hangs. The same three phases with and without the mesh:

- 504 for the first ~22 s: each page waited out `frontend`'s 5 s deadline, while `cartservice`'s Redis client waited its own 5 s.
- 503 at once from then on (`Can't access cart storage`, 2532 pages in both), once that client gave the connection up.
- 200 in the same second Redis resumed.

Without the mesh, 14 s in, `cartservice` also refused 100 calls with `ENHANCE_YOUR_CALM` within 0.7 s (429 for the user), and then closed `frontend`'s connection: 100 more pages with 503 (`connection reset by peer`). That is Kestrel's guard against floods of cancelled calls. Kestrel allows 100 calls open on a connection; when `frontend` gives up on a call at its deadline, its client counts it as finished and opens another on the same connection, while the handler behind the cancelled one is still waiting for Redis. Past 100 handlers still running, Kestrel refuses the new calls, and after enough refusals it drops the connection.

With the mesh, none of that: no 429 and no reset. `frontend` talks to its own proxy, which sets no low limit, and the proxy of `cartservice`, the one that talks to Kestrel, opened two more connections (from 1 to 3) instead of overfilling one; Kestrel reset no call. Those counters of the proxy aren't kept by default: for this test, an annotation `proxy.istio.io/config` on the two Deployments added `.*upstream_cx_total`, `.*_reset`, `.*goaway.*` and `.*http2\..*` to its `proxyStatsMatcher`, and the proxy then lists them (`kubectl exec <pod> -c istio-proxy -- pilot-agent request GET stats`).

One more difference with the mesh: 48 of the ~670 pages that ran out of time came back as 503 instead of 504. `frontend`'s proxy enforces the same deadline, which travels with each call, and when it gives up first it answers that the service is unavailable. Counting failures, 503 and 504 go together.

```sh
kubectl apply -k kind/load -n boutique                       # 50 page loads a second
docker exec <node> kill -STOP <pid>                          # redis-server, from its node
docker exec <node> kill -CONT <pid>                          # 60 s later
kubectl logs deploy/frontend -n boutique --since=3m | grep '"request error"' | grep -oE 'code = [A-Za-z]+' | sort | uniq -c
```

**Decided:** no limit of gRPC streams is touched. The mesh is in the four scenarios and keeps both the queue of calls on `frontend`'s single connection and Kestrel's guard out of the way; only variant A0 runs without it, in the performance test, with no failures and a handful of calls open at a time.

**Fix:** a memory limit of Redis's own, below the container's, and no snapshots (Task 8):

```sh
kubectl patch deployment redis-cart -n boutique --type=json \
  -p '[{"op":"add","path":"/spec/template/spec/containers/0/args","value":["redis-server","--save","","--maxmemory","200mb","--maxmemory-policy","volatile-lru"]}]'
```

With the same filler for 78 s, Redis stayed at 200 MB by evicting the least recently used carts with an expiry (all of them have one: 48 h), 155 225 of them; the container stayed at 217 of 256 MiB, with no restarts, and the user saw nothing. When Redis fills, the oldest carts go, not all of them and not the service.

**The JVM of `adservice`** (pending from Task 8). Its heap isn't what takes its memory. At 50 page loads a second, about 55 ads a second, with its limit of 300Mi:

| | Measured |
|---|---|
| Collector and maximum heap the JVM picks | Serial GC and 126 MiB, its own default: 25 % of the limit, 75 MiB, is less |
| Maximum heap with `-XX:MaxRAMPercentage=75` | 226 MiB |
| Heap in use | 6 MiB after each collection, 8 MiB reserved |
| Collections | One every ~7 s, under 2.5 ms each, none of the whole heap in 3 min |
| Memory of the process | ~91 MiB, almost all outside the heap: code, threads, network buffers |

```sh
kubectl exec -n boutique deploy/adservice -- /opt/java/bin/java -XX:+PrintFlagsFinal -version | grep -E ' (MaxHeapSize|UseSerialGC) '
kubectl set env deployment/adservice -n boutique JAVA_OPTS=-Xlog:gc:stdout:uptime   # lines that aren't JSON: only to measure
```

The first command starts a second JVM in the same container, which sees the same limit. `MaxRAMPercentage` isn't needed.

## 6. Pending for resources or quota

A pod can be refused in three places, and only one of them leaves a `Pending` pod:

| Who says no | Provoked | What there is | Where it shows |
|---|---|---|---|
| The scheduler | A fourth replica of [`big.yaml`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/lab/big.yaml), 4 CPU each | A `Pending` pod: `0/4 nodes are available: 1 node(s) had untolerated taint(s), 3 Insufficient cpu` | The events of the pod |
| The `LimitRange` | A container with a CPU limit of 2, over its maximum of 1 | No pod: `maximum cpu usage per Container is 1, but limit is 2` | The answer to `kubectl apply` |
| The `ResourceQuota` | A Deployment of 8 replicas where 4 fit | No pod, and the Deployment at `4/8` | The events of the ReplicaSet: `FailedCreate ... exceeded quota: lab, requested: pods=1, used: pods=5, limited: pods=5` |

```sh
kubectl apply -n lab -f kind/lab/big.yaml && kubectl scale deployment/big -n lab --replicas=4
kubectl apply -n lab -f kind/lab/quota.yaml                          # the LimitRange and the ResourceQuota
kubectl create deployment many -n lab --image=registry.k8s.io/pause:3.10 --replicas=8
kubectl get events -n lab --field-selector reason=FailedCreate
```

**The scheduler counts requests, not use.** The three `big` pods used no CPU and still took 4 of the 8 CPU of each worker. `Insufficient cpu` means that no single node has room for the requests of the pod: ~10 CPU were free, but 3.3 on each worker. The taint is the control plane's, which takes no pods of the app.

**The `LimitRange` fills in.** A container that sets no resources gets its defaults (here 100m and 64Mi requested, 200m and 128Mi of limit), so the pod is Burstable, not BestEffort, and its annotation `kubernetes.io/limit-ranger` says so. Without a `LimitRange`, a quota on CPU and memory rejects such a pod: `failed quota: lab: must specify limits.cpu for: pause; ...`. A pod being deleted counts in the quota until it's gone.

**An exact quota on the shop.** `kubectl create quota boutique -n boutique --hard=pods=13` leaves room for the 13 pods there were, and no more. On `productcatalogservice`:

| | No quota | Exact quota |
|---|---|---|
| Rollout | Done | Stuck: the new ReplicaSet at `DESIRED 1`, `CURRENT 0`, and `ReplicaFailure=True FailedCreate` in the Deployment. The old pod keeps serving: the user sees nothing, and the new version never comes |
| `kubectl delete pod` | Ready in ~1 s, 503 for 2.8 s | `FailedCreate` while the old pod stops; ready in 1.5 s, 503 for 2.4 s |
| `kubectl delete pod`, with a 5 s `preStop` pause | Ready in 1.2 s, nothing (2 of 2) | Ready in 6.3 s (2 of 2), 503 for 2.3 s and 2.9 s |

A rollout needs one more pod for a while (`maxSurge`), and a deleted pod counts until it's gone, its pause included. So an exact quota stops rollouts without a sound, and makes the replacement of a pod wait for the old one: the pause that spares the user errors (fault 3) then costs them errors. **Fix:** room in the quota for one more pod per Deployment, in requests and limits as well as in the count.

**Everything at once needs more** (Task 12, 2026-12-03): with the eleven Deployments of D restarted in one command, the namespace got to 4.97 of the 5 CPU it may reserve, and the quota refused 10 pods, which got in on a later attempt; it was all done in 32 s. Each old pod counts until its pause is over, while the next new one is already going in: two more per Deployment for a moment, and not one. With `frontend` and the catalog alone, and the noisy neighbor of E3 on, 3.57 CPU and none refused. Not touched: no run restarts the whole shop.

**The quota is the slowest step of the admission** (security block): before the pod is stored, the API server writes the new usage to the `ResourceQuota`, 8-30 ms per pod in kind, against 0.1 ms for Pod Security Admission and the `LimitRange`, and 3-12 ms for Kyverno. A namespace without a `LimitRange` sometimes pays 5-11 ms in `LimitRanger` instead: it looks up the API when its cache has none for the namespace, and keeps that answer for 30 s.

## 7. CPU throttling

A CPU limit works in periods of 100 ms: with 200m, a container may use 20 ms of CPU in each, across all its threads, and then waits for the next period, even if the node has CPU to spare. The kernel counts the periods in which that happened.

**Provoked:** 50 page loads a second with the limits of the manifests, then lower limits for `cartservice`, changed on the running pod with no restart (in-place resize):

```sh
kubectl patch pod <pod> -n boutique --subresource resize \
  -p '{"spec":{"containers":[{"name":"server","resources":{"requests":{"cpu":"50m"},"limits":{"cpu":"50m"}}}]}}'
```

| Container and CPU limit | CPU used | Periods throttled | User p50 / p95 |
|---|---|---|---|
| None under load (idle, the user alone) | | 0 % | 9 / 12 ms |
| `frontend`, 200m (the manifests) | 202m | 92 % | 8 / 73-86 ms |
| `frontend`, no limit | 247m | | 7 / 10-13 ms |
| `cartservice`, 300m (the manifests), `frontend` with no limit | 58m | 0 % | 7 / 10-13 ms |
| `cartservice`, 100m | 55m | 12 % | 8 / 12-18 ms |
| `cartservice`, 50m | 47m | 33 % | 8 / 66-99 ms |
| `cartservice`, 20m | 21m | 79 % | ~90 / 103-185 ms |

- **At 50 page loads a second `frontend` is right at its limit.** On 2026-11-29, with the same manifests, the median of the user itself went to ~200 ms: a small difference in the machine tips it from throttled to saturated. The resilience block ran at 20 page loads a second.
- **The user pays in the tail first.** `frontend` needed a quarter more than its limit: the median didn't move and the p95 grew 7 times, with the slowest requests at ~100 ms, a whole period. The median moves too only when a container gets far less than it needs.
- **A container is throttled below its limit.** `cartservice` used about half of its 100m and was throttled in 12 % of the periods: the work comes in bursts, and a burst spends the share of a period in a few ms.
- **Steady throttling doesn't fail the probes:** a health check needs very little CPU. None failed, even at 20m, and every liveness check of `frontend`, before and while it was throttled at 92 %, took under 0.1 s.
- **A cold start does.** The case of `cartservice` in fault 2, now under load:

| `cartservice` starting under load | CPU used in its first 40 s | Periods throttled | First liveness check | Slowest request of the user once it got traffic |
|---|---|---|---|---|
| 300m (the manifests) | 68m | 64 % | Failed (7 of 7 starts so far) | 1.5 s |
| No CPU limit | 150m | | Passed | 0.3 s |

.NET compiles the code of each call the first time it runs, and needs a burst of CPU for it, which the limit spreads over many periods.

**Signals:** the p95 of the user grows and the median doesn't; the slowest requests cluster at ~100 ms; the CPU used is close to the limit, or not. Nothing in the events or the logs: no restart, no error. The counters are in cAdvisor, on the kubelet of the pod's node:

```sh
kubectl get --raw /api/v1/nodes/<node>/proxy/metrics/cadvisor |
  grep -E 'container_cpu_(usage_seconds|cfs_periods|cfs_throttled_periods)_total' | grep 'pod="<pod>"'
```

**Fix:** limits sized from the use measured at the load of the campaign, with room. Those of the manifests come from Google's original and already fall short at 50 page loads a second (Task 8).

## 8. Noisy neighbor

**Provoked:** a pod of stress-ng (the one that [`e3-neighbor.yaml`](../isolation/e3-neighbor.yaml) comes from) keeping 8 CPU threads busy on the node of `frontend` (pod affinity), with 20 page loads a second in the background, so that the limit of `frontend` throttles it little:

| The neighbor | CPU it used | User p50 / p95 |
|---|---|---|
| None | | 9-11 / 14-39 ms |
| No requests, no limit (BestEffort) | 7.9 CPU, the whole machine | 10-11 / 15-20 ms |
| Requests 4 CPU, no limit | 7.0 CPU | 60-70 / 106-130 ms |
| Requests 4 CPU, limit 4 | 4.0 CPU, throttled in every period | 7-8 / 39-42 ms |

**Why the first one does no harm:** when CPU is short, the kernel shares it among the pods of a node in proportion to their CPU requests, the weight the kubelet gives their cgroups. A pod that requests none gets what the others leave, however much it wants. Requesting 4 CPU, the neighbor weighs 40 times as much as `frontend`, which requests 100m, and wins. With a limit, it can't take more than 4 of the 8, and what is left is enough. The p95 still grows a bit, since in kind all the nodes share the cores of the same machine.

**Signals:** the latency of the user grows while the pods of the shop use no more CPU than before, and their own limits throttle them no more (here less: `frontend` used 81-83m, against 165m without the neighbor): the CPU of the node went elsewhere. `kubectl describe node` lists the requests of the neighbor, and cAdvisor its use.

**For the experiment (E3):** the neighbor has to request CPU in all four. Then a `LimitRange` whose default limit is below that request rejects the pod (`must be less than or equal to cpu limit of 200m`, fault 51). Decided in Task 12 (ADR 0009): it reserves 200m, and the `LimitRange` of B and D gives it a limit of 200m.

**In the scenarios, with the mesh** (Task 12, 2026-12-03), a neighbor without requests does hurt: in A, the slowest pages went from 36 to 102 ms, and from 46 to 154 ms another time. Here the pods of the shop had their requests; those of A only reserve the 20m of their proxy, and each page goes through twice as many processes, each of which waits for its turn on a busy CPU. What the neighbor reserves multiplies it: 226 ms with 100m, 326 to 415 with 200m, 2.7 s with 1 CPU, and with 4, one page in five failed. In B, whose services reserve theirs, 113 ms with 200m and no limit, and 46 with the limit of 200m that the namespace gives it.

## 9. `drain` of a node, with and without PDB

`kubectl drain` cordons a node, so that no new pod goes there, and evicts its pods through the Eviction API, which keeps the `PodDisruptionBudget`s; their controllers create them again on other nodes. A PDB says how many pods of a service have to stay available through evictions ([`pdb.yaml`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/lab/pdb.yaml): `minAvailable: 1`).

**Provoked:** drains of `boutique-worker2`, with `productcatalogservice` alone on it and the watch pod on another node. With two replicas, the drained one was the one `frontend` sent its calls to (see below).

```sh
kubectl drain boutique-worker2 --ignore-daemonsets --timeout=60s
kubectl apply -n boutique -f kind/lab/pdb.yaml
kubectl uncordon boutique-worker2
```

| Replicas of `productcatalogservice` | The drain | The user saw |
|---|---|---|
| 1, no PDB | Done in 1.1 s | 503 for 2.8 s, as with a `kubectl delete pod` |
| 1, PDB | Retried every 5 s until its `--timeout`, then failed (exit code 1), and left the node cordoned | Nothing |
| 2 spread over two nodes ([`spread.yaml`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/lab/spread.yaml)), PDB | Done in 1.1 s | Nothing (2 of 4); 503 for 0.9 and 1.0 s (2 of 4) |
| The same, with a 5 s `preStop` pause | Done in 6.1 s: it waits for the pause | Nothing (3 of 3) |
| 2 on the same node, no PDB | Both evicted at once, done in 2.1 s | 503 for 2.9 s |
| 2 on the same node, PDB | One, then the other once its replacement was ready: 7.7 s | 503 for 1.0 s |

```sh
kubectl patch deployment productcatalogservice -n boutique \
  -p '{"spec":{"template":{"spec":{"containers":[{"name":"server","lifecycle":{"preStop":{"sleep":{"seconds":5}}}}]}}}}'
```

- **A drain takes every pod of the node.** By default it refuses DaemonSet pods (`--ignore-daemonsets`), pods with an `emptyDir` (`--delete-emptydir-data`: `redis-cart`, whose carts would go with the pod) and pods with no controller (`--force`: the watch pod, which no one would create again). `kubectl drain <node> --dry-run=server` lists them: on `boutique-worker3` there were six, `frontend`, `cartservice` and `redis-cart` among them.
- **A PDB over a single replica stops the maintenance of its node for good:** `Cannot evict pod as it would violate the pod's disruption budget`, with `ALLOWED DISRUPTIONS` at 0, while the user sees nothing. A node upgrade waits the same way. With two replicas it allows one eviction at a time, which only matters when both are on the same node.
- **A PDB only stops evictions.** With the same budget at 0, a `NoExecute` taint took the pod (503 for 2.3 s; fault 11). A `kubectl delete pod`, Chaos Mesh's kill or a node that fails don't go through evictions either.
- **With two replicas, only the one `frontend` uses counts.** `frontend` keeps a single gRPC connection per service, so all its calls go to one replica and the other gets none (fault 14). When that one is stopped, `frontend` reconnects at once, and half the times Cilium still sends the new connection to the pod being stopped, which no longer listens (fault 3): 1 s of reconnect backoff. The same happened in rollouts and scale-downs with two to four replicas: 20 pods stopped, three cuts of ~1 s. The `preStop` pause keeps the old pod serving until it is out of the Service, and `frontend` reconnected to the new one.

**Signals:** `SchedulingDisabled` in `kubectl get nodes` (the taint `node.kubernetes.io/unschedulable`), the retries of `kubectl drain`, `ALLOWED DISRUPTIONS` in `kubectl get pdb`. Which replica `frontend` uses: the connections from its pod IP in the sockets of each replica, read on its node (`/proc/<pid>/net/tcp6`, in hex, with the PID from `crictl inspect`). The connection table of Cilium (`cilium-dbg bpf ct list global`) also keeps entries of connections already closed.

**Fix:** the resilience factor as a whole: two replicas spread over the nodes, a PDB, and the `preStop` pause. A PDB only where there are two replicas (never on `redis-cart`), and `kubectl uncordon` after every drain, also after one that failed.

## 10. Placement rule that can't be met

A required rule (node affinity, pod anti-affinity, topology spread) is a filter of the scheduler: when no node passes it, the pod stays `Pending`, and a rollout that needs it stops. The scheduler's scores can be seen in its log ([`kind/README.md`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#the-schedulers-scores)).

**Provoked** on `productcatalogservice`:

| Rule | What there was | The reason, in `FailedScheduling` |
|---|---|---|
| Required node affinity to a label no node has | New pod `Pending`, rollout stuck, the old pod serving | `3 node(s) didn't match Pod's node affinity/selector` |
| The label put on `boutique-worker3`, then taken off | Placed 70 ms after the label; it kept running without it. Once deleted, its replacement stayed `Pending` and the Service had no endpoints: the shop without its catalog | |
| Required anti-affinity by node ([`anti-affinity.yaml`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/lab/anti-affinity.yaml)), 4 replicas, 3 workers | The fourth `Pending` | `3 node(s) didn't match pod anti-affinity rules` |
| The same, 3 replicas and a rollout | The extra pod of the rollout `Pending`: rollout stuck, the user saw nothing | |
| Anti-affinity changed to topology spread in the running Deployment | Rollout stuck: the old pods kept the new ones off their nodes | `3 node(s) didn't satisfy existing pods anti-affinity rules` |
| Topology spread by node, `maxSkew: 1`, 3 replicas and a rollout | Rollout stuck: the control plane counted as a node with no pods | `3 node(s) didn't match pod topology spread constraints` |
| The same, with `nodeTaintsPolicy: Honor` | Done, but 2-1-0: the new pods spread around the old ones, which then went | |
| Also with `matchLabelKeys: [pod-template-hash]` | 1-1-1 after each of two rollouts | |
| Topology spread by zone | `Pending`: the nodes of kind have no zone label | `didn't match pod topology spread constraints (missing required label)` |
| One patch for every service: `labelSelector` on the key `app` and `matchLabelKeys: [app, pod-template-hash]` | Deployment accepted, every new pod refused by the API, the old one serving (resilience block) | No `FailedScheduling`: `FailedCreate` in the ReplicaSet, `"app": exists in both matchLabelKeys and labelSelector` |

```sh
kubectl patch deployment productcatalogservice -n boutique --patch-file kind/lab/spread.yaml
kubectl get events -n boutique --field-selector reason=FailedScheduling
kubectl replace -n boutique -k kustomize/base   # back to git
```

- **A rule is only checked when a pod is placed** (*IgnoredDuringExecution*). A node that loses the label keeps its pods, and nothing moves pods to rebalance them: the two CoreDNS replicas prefer different nodes and have shared `boutique-worker` since the cluster was created. A rule that stops being met shows at the next move: a delete, a drain, the kill of E2.
- **The event gives one reason per node: the first filter it failed.** The change from anti-affinity to spread was stopped by both rules; the second only showed once the first was fixed.
- **A preference that can't be met says nothing.** A preferred affinity to a label no node had gave 0 points to every node, and the pod went where it would have gone anyway.
- **These rules stop rollouts as silently as an exact quota** (fault 6): the old pods serve, `kubectl rollout status` fails after 10 min, and the new version never comes.

**Fix:** for the resilience factor, topology spread by node with `DoNotSchedule`, `matchLabelKeys: [pod-template-hash]` and `nodeTaintsPolicy: Honor` ([`spread.yaml`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/lab/spread.yaml), which takes an empty `labelSelector` and `matchLabelKeys: [app, pod-template-hash]`, so that one patch serves every service): more replicas than nodes still fit, a rollout has room for its extra pod, and it ends even. Not anti-affinity: with as many replicas as `app` nodes, every rollout would stop. Not by zone, which kind doesn't have.

## 11. A node that hangs

**Provoked:** `boutique-worker2` frozen with `docker pause` for 7 min 41 s, with `productcatalogservice` alone on it. Every process of the node stops, its kubelet and its pod, while its kernel still answers on the network.

```sh
docker pause boutique-worker2
docker unpause boutique-worker2
```

| After the freeze | Kubernetes | The user |
|---|---|---|
| 0 s | | 504 on every page: each request waits for the 5 s deadline of `frontend` |
| 52-54 s | Node `Unknown`, with the taints `node.kubernetes.io/unreachable` (`NoSchedule` and `NoExecute`); the pod not ready, out of the Service | 504 |
| 352 s | Pod evicted, 300 s after the taint; its replacement ready on `boutique-worker3` 3 s later | 504 |
| 7 min 41 s | Node back; the old pod removed | 200, after 459.2 s of 504 |

- **Every pod tolerates for 300 s a node that stops answering.** Kubernetes gives every pod that sets none the tolerations `node.kubernetes.io/not-ready` and `node.kubernetes.io/unreachable`, `NoExecute`, for 300 s. With one replica, a node that hangs takes ~6 min (54 s + 300 s) before its pods are replaced.
- **The user wasn't served even then.** `frontend` kept its gRPC connection to the frozen pod: nothing refused or closed it, since the kernel of the node still acknowledged it, and Cilium keeps a terminating backend for the connections it already had (`terminating-not-serving` in `cilium-dbg service list`). Each call waited for its deadline (`DeadlineExceeded` in the logs of `frontend`) for 1 min 44 s after the new pod was ready, until the node came back. Kubernetes had done all it does; the user was still down. By the same mechanism, a second replica doesn't help while `frontend`'s only connection is on the frozen one: a single frozen pod kept it hung with the pod already out of the Service (fault 15).
- **A `NoExecute` taint put by hand evicts at once.** On `boutique-worker2`, its three pods went in the same second (503 for 2.9 s), and a pod that tolerated it for 30 s ([`noexecute.yaml`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/lab/noexecute.yaml)) went 30 s later. It ignores PDBs (fault 9).

**Signals:** the node `NotReady` or `Unknown`, with its taints; pods `Terminating` that never finish; the IP of the old pod as `terminating-not-serving` in Cilium's Service; 504 with `DeadlineExceeded`, not 503 with `connection refused` as when the pod is gone (fault 4).

```sh
kubectl get node boutique-worker2 -o jsonpath='{.spec.taints}'
kubectl exec -n kube-system <cilium pod of the node of frontend> -c cilium-agent -- cilium-dbg service list
```

**What changes it:** a shorter `tolerationSeconds` for those two taints in the pods of the app replaces them sooner, and has to be the same in the four scenarios; replicas on other nodes keep the Service with a ready pod; whether the mesh ends the stuck connection (Envoy balances each request, and its outlier detection ejects a replica that fails) is to be checked in the mesh block. A node that hangs is not part of the campaign: E2 kills a pod.

**With the mesh** (mesh block): not provoked. Each worker that held a replica of the catalog also held `frontend`, the watch or `istiod`, and freezing it would have mixed in another fault. From the frozen pod of fault 15 with the mesh, what to expect, still to check: the proxy of `frontend` stops sending requests to a pod as soon as it is not ready, over the connections already open too, so the hung connection that kept the user waiting for minutes would end when the node is given up for lost (~54 s here), not when it comes back; with one replica the user would then get `no healthy upstream` (503) until the replacement is ready, ~5 min later. With the circuit breaker and the deadlines of fault 20, the replica on the node would be ejected within a second or two.

## 12. DNS failure

**Provoked:** CoreDNS scaled to 0 for 1 min 37 s, with the watch pod pointed at the ClusterIP of `frontend` (as a user from outside the cluster, who never asks CoreDNS; [`kind/README.md`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#watch-the-shop)). Its two replicas shared `boutique-worker`, so this is also what the loss of that node would do to the DNS.

```sh
kubectl scale deployment/coredns -n kube-system --replicas=0
kubectl scale deployment/coredns -n kube-system --replicas=2
```

| While CoreDNS was down | The user saw |
|---|---|
| The shop running | Nothing |
| The catalog pod deleted | 503 for 2.7 s, as with the DNS up (fault 3) |
| The `frontend` pod deleted | No answer for 11.7 s (the new pod getting ready), then 503 on every page |
| CoreDNS back, ready 2 s after scaling up | 503 for 11.6 s more: 73.9 s in a row |

- **A Service needs the DNS only once.** `frontend` asks for the address of a service at its first call, and again when its connection breaks; if the DNS fails then, grpc-go keeps the address it had. The ClusterIP doesn't change when the pod does, so the deleted catalog pod cost what it always costs, while `frontend` logged `name resolver error`.
- **A new pod has nothing to keep.** The new `frontend` got ready (its readiness probe doesn't call other services) and failed every page at once: `dns: A record lookup error: lookup productcatalogservice on 10.96.0.10:53: read udp ...: read: connection refused`. With no pod behind the `kube-dns` Service, Cilium refuses each query at once.
- **The user waits longer than the DNS.** After a failed lookup, the client waits longer each time before the next one, like the reconnect backoff of fault 4: the user was served 11.6 s after CoreDNS was ready.
- **k6 keeps each answer 5 minutes,** and only asks on a new connection: with `http://frontend`, the watch itself would have shown none of this.

**Signals:** `dns: A record lookup error` in the logs of the pods that start or reconnect, with `connection refused` (no CoreDNS) or `i/o timeout` (the queries dropped, fault 13); `kubectl get endpointslices -n kube-system -l kubernetes.io/service-name=kube-dns` with no endpoints; `nslookup` from a pod (the `intruder` of [`e3-intruder.yaml`](../isolation/e3-intruder.yaml)): `Connection refused` at once.

**Fix and placement:** CoreDNS back. Its two replicas had shared `boutique-worker` since the cluster was created: CoreDNS prefers its replicas on different nodes (preferred anti-affinity), but a preference is checked only when a pod is placed (fault 10), and only one worker was ready then. Scaled back up with every node ready, they went to `boutique-control-plane` and `boutique-worker2`, and they stayed there. `kind/up.sh` did it for each new cluster until 2026-12-22; now they may share a node again, which a local cluster can live with. In AKS, where they go depends on the `sistema` pool: to check in the first session (Task 7).

## 13. NetworkPolicy that blocks by mistake

Under [`netpol-deny-all.yaml`](../kustomize/components/security/netpol-deny-all.yaml) and [`netpol-shop.yaml`](../kustomize/components/security/netpol-shop.yaml), with the shop healthy (e2e Job green), one mistake at a time:

```sh
kubectl delete netpol allow-dns -n boutique
kubectl patch netpol frontend -n boutique --type=json -p '[{"op":"replace","path":"/spec/ingress/0/ports/0/port","value":80}]'
kubectl delete netpol productcatalogservice -n boutique
kubectl apply -n boutique -f kustomize/components/security/netpol-shop.yaml        # back to the right rules
```

| Mistake | The user saw | Back to the right rules |
|---|---|---|
| The rules forgotten, the deny-all alone | No answer at once, on open connections too (50.5 s) | 503 for ~5 s more: `cartservice` had lost Redis (`Can't access cart storage`) |
| The DNS rule forgotten, the shop running | Nothing | |
| The same, and `frontend` deleted | 504 for 25.5 s (`dial udp 10.96.0.10:53: i/o timeout`, at the 5 s deadline), then 503 at once | 6.5 s more |
| The port of the Service (80) in the rule of `frontend`, not the pod's (8082) | No answer at once | Served at once |
| The rule of the catalog forgotten | 504 on every page (`DeadlineExceeded`) | Served at once: the connection had stayed open |

- **A policy drops without an answer.** The caller waits until its deadline: 504 at 5 s for `frontend`, a timeout for the watch. A pod that is gone gives 503 at once (fault 4). With the DNS, the same: a dropped query waits (`i/o timeout`), a query with no CoreDNS is refused (fault 12).
- **It applies at once, to the connections already open.** The watch's next packet on its open connection was dropped (`tcp ACK` in the drop below), and `cartservice` lost its connection to Redis.
- **The port is the pod's.** Cilium translates the ClusterIP before it checks a policy, so the rule sees 8082, the port of the container, and 80, the port of the Service, matches nothing.
- **A missing DNS rule waits for the next pod.** Running pods already have their addresses (fault 12): the mistake showed only once `frontend` restarted.

**Diagnosis without Hubble:** the agent of Cilium on the node of either end shows each drop, with both pod IPs and the port, and counts them:

```sh
kubectl exec -n kube-system <cilium pod of the node> -c cilium-agent -- cilium-dbg monitor --type drop
kubectl exec -n kube-system <cilium pod of the node> -c cilium-agent -- cilium-dbg metrics list | grep 'Policy denied'
kubectl describe netpol frontend -n boutique
```

```text
xx drop (Policy denied) ... 10.244.3.215:51357 -> 10.244.2.174:53 udp                  # the DNS rule forgotten
xx drop (Policy denied) ... 10.244.2.60:36752 -> 10.244.3.215:8082 tcp ACK             # port 80 in the rule of frontend
cilium_drop_count_total   direction=EGRESS reason=Policy denied   65.000000
To Port: 80/TCP
From: <any> (traffic not restricted by source)
```

The metric has no pod or namespace: it says that something is dropped on the node, and the monitor says what.

**The kubelet's probes pass.** Through every mistake, the deny-all alone included, no pod stopped being ready or restarted: the probes come from the pod's own node, and Cilium lets that traffic through. So a policy can make a gray failure by hand: [`netpol-gray.yaml`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/lab/netpol-gray.yaml) closes the pods labeled `fault=gray` to everyone. Over the replica of `productcatalogservice` that `frontend` used, of two, with no other policies:

| | |
|---|---|
| The closed pod | `1/1 Running`, `ready=true` in the EndpointSlice; 64 liveness and 65 readiness checks, all successful |
| The user | 504 for 25.5 s, then the connection was reset and `frontend`'s reconnects landed on the same pod (`drop ... tcp SYN`): 504 and 503 for 119 s in all, until a reconnect went to the other replica |
| Kubernetes | Nothing: the pod is ready |

Two limits for the resilience block (fault 15):

- **Policies only add.** With the shop's rules in place (scenarios B and D), the gray policy takes nothing away, and the user saw nothing. A `CiliumNetworkPolicy` can deny, and a deny wins ([`cnp-gray.yaml`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/lab/cnp-gray.yaml)): 504 at once, the pod still ready, its probes successful.
- **Cilium knows a pod by its labels.** After `kubectl label pod`, the pod took 29 s, both times, to get its new identity, and the policy only applied then. A new policy over labels already there applied at once.

**Fix:** `kubectl apply` of the right rules, and an e2e Job after every change to the policies, followed by a restart of a pod, which brings out a forgotten DNS rule. The deny-all and its rules go in the same apply.

**The traffic of the mesh** (mesh block): the e2e Job, with its own NetworkPolicy (out only to `frontend` and the DNS), in a namespace with the Istio sidecar. The proxy of the Job asks `istiod` for its certificate and config on port 15012, and the policy dropped it (`drop (Policy denied) ... -> <istiod>:15012 tcp SYN`). The proxy never got ready, and as a native sidecar it holds the app until it is: the Job stayed `Init:1/2`, k6 never started, and the only trace was in the proxy's log (`dial tcp <istiod>:15012: i/o timeout`). Nothing fails: it would have waited 10 min for the proxy's startup probe, and then started over. **Fix:** an egress rule to the pods of `istiod` on 15012 in the policies of the e2e, watch and load pods, harmless without the mesh; with it, the Job passed and completed, its proxy included. The shop's own policies with the mesh need the same rule: fault 22.

## 14. Unbalanced gRPC replicas without the mesh

**Provoked:** two replicas of `productcatalogservice` and of `currencyservice`, spread over the workers ([`spread.yaml`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/lab/spread.yaml)), with 20 page loads a second and the watch pod; then two replicas of `frontend` as well. The work of each replica is its CPU in cAdvisor, and its clients are the connections in its sockets ([`kind/README.md`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#a-pods-connections)).

```sh
kubectl patch deployment currencyservice -n boutique --patch-file kind/lab/spread.yaml
kubectl scale deployment currencyservice -n boutique --replicas=2
```

| One `frontend` | The replica `frontend` is connected to | The other one |
|---|---|---|
| `currencyservice` | 87m of CPU | 1m, its probes: no client at all |
| `productcatalogservice` | 79m | 14m: only `recommendationservice` |

- **One connection, one replica.** `frontend` opens one gRPC connection per service and Cilium chooses a backend only when a connection opens, so every call of `frontend` goes to one replica. The second one is a spare, not a half: it only works for the clients that happened to connect to it.
- **Killing the replica in use** (pod-kill, as E2) cost the user 503 for 1.0 s in 3 of 9 kills, when the reconnect hit the pod being stopped (fault 3), and nothing in 6. **Killing the other one** cost nothing (4 of 4).
- **Everyone ends on the survivor.** At a kill, the clients of the dead replica reconnect at once, while its replacement isn't ready yet (under 1 s for the catalog, ~11 s for the currency): the only ready backend is the other replica, and they all go there. In 4 kills with two `frontend`s, every client ended on the surviving replica and the new pod got none. Nothing moves them back: the imbalance only grows.
- **Two `frontend`s split the users the same way.** The watch keeps one connection to one `frontend` (147m of CPU, against 56m for the other one, which only had the load). Each `frontend` has its own connection to each service, on the replica chance gave it: the catalog got one `frontend` each (78m and 19m), the currency both on the same replica (105m and 1m). A kill only cost pages to a `frontend` whose connection was on the dead replica, and not every time: 10 failed pages in 2 of 4 kills, on one `frontend` each time.

**Signals:** a replica with ~1m of CPU, what its probes cost, is a replica with no client; its sockets show no connection from `frontend`. Nothing in Kubernetes: both replicas are ready and in the Service.

**What changes it:** the mesh, where Envoy balances each request over the replicas instead of each connection (to check in the mesh block). Not the code, which is frozen. For E2, without the mesh, killing one of two replicas at random would split the runs in two: half of them nothing, half a reconnect.

**With the mesh** (mesh block): the proxy of `frontend` sent 3464 and 3449 requests to each replica of `productcatalogservice` in a minute (`rq_total` of each endpoint in `clusters`, [the note](notes/mesh.md#how-it-is-measured)). `frontend` keeps a single connection, to its own proxy, which chooses a replica for each request. The proxy sees the ClusterIP of the Service, not a pod IP Cilium already chose: in `frontend`'s sockets, the app's connection goes to the ClusterIP and the proxy's to each pod (Cilium resolves Services at the socket only for host-network processes, `socketLB.hostNamespaceOnly`). With a pod IP it goes on sharing out the calls to the catalog, and loses those to `frontend` ([a Cilium that chooses first](notes/azure-session.md#broken-on-purpose)). For E2, killing either replica is the same.

## 15. Gray failure: a `Ready` replica that doesn't serve

**Provoked:** two replicas of `productcatalogservice`, one `frontend`, 20 page loads a second and the watch pod. One replica failed while it stays ready, in three ways: closed in silence by a NetworkPolicy ([`netpol-gray.yaml`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/lab/netpol-gray.yaml); the label first, and the policy once Cilium shows it, ~36 s later), refusing its callers with a reset while its node still reaches it ([`kind/README.md`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#refuse-a-replicas-callers)), and frozen ([`kind/README.md`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#freeze-a-pod)).

| On the replica `frontend` used | The replica | The user saw |
|---|---|---|
| Closed in silence | Ready, no restarts; 120 liveness and 121 readiness checks, all successful | 504 on every page for 938.8 s (15.6 min), until `frontend` gave up on its connection and reconnected to the other replica |
| Refusing its callers | Ready, no restarts, every check successful | 503 for 1.0 s, then served by the other replica |
| Frozen, with the probes of the manifests | Not ready after ~20 s; liveness failed 3 times, restart at 30 s; killed at 60 s (exit code 137) | 504 for 56.1 s, then 503 for 4.4 s: served after 60.6 s |
| Frozen, with no liveness probe | Not ready after 28 s, out of the Service, no restart | 504 for 112.3 s, until the process was thawed |
| Closed in silence or refusing, on the other replica | Ready | Nothing; 0 failed pages in 60 s |

```sh
kubectl label pod <pod> -n boutique fault=gray && kubectl apply -n boutique -f kind/lab/netpol-gray.yaml
docker exec <node> nsenter -t <pid> -n iptables -I INPUT -p tcp --dport 3550 ! -s <cilium_host> -j REJECT --reject-with tcp-reset
docker exec <node> kill -STOP <pid>
```

- **Silence holds the line for minutes.** With its packets dropped, `frontend`'s connection stayed open and kept retransmitting (`ss -tnoi`: `timer:(on,1min16sec,11)`, the 11th retransmission and the next in over a minute), and each call waited for its deadline (`DeadlineExceeded`). The replica had already dropped its own side (no connection left in its sockets), and nothing told `frontend`. What ended it was `frontend`'s own kernel, after 15 retransmissions (`net.ipv4.tcp_retries2`), ~15 min. In fault 13, with the user alone, a reset came after 25.5 s instead: how long a silent cut lasts depends on what ends the connection, and nothing in Kubernetes does.
- **A refusal is over in a second.** The reset reached `frontend` at once (`connection reset by peer`; the first reconnect landed on the same replica, `connection refused`), the reconnect backoff waited 1 s, and the next one landed on the other replica. A refusing replica only costs the reconnects that hit it.
- **But it is a trap for the next reconnect.** With the other replica refusing, killing the good one sent the reconnects to the refusing one, the only ready backend while the new pod started: 503 for 2.5 s, 75 failed pages, against 1.0 s at most without it (fault 14).
- **Out of the Service doesn't mean out of use.** Frozen, the replica failed its probes and left the Service after 20-30 s. Cilium kept it as `(maintenance)` (`cilium-dbg service list` on the node of `frontend`): no new connection goes to it, and the open ones keep going there, while the kernel of the frozen pod still acknowledges them. `frontend` was freed only when its connection broke: at the SIGKILL that ended the grace period of the restart (a stopped process doesn't take SIGTERM, so the kubelet waited the whole 30 s), or by thawing the process, after which the same connection served again. This answers fault 11: with two replicas, `frontend` stays hung while its connection is on the frozen one. Unlike a frozen node, the kubelet is still there and restarts the pod.

**Signals:** the replica ready and its probes successful, while `frontend` logs errors for one service only: `DeadlineExceeded` (silence, freeze) or `connection reset by peer` and `connection refused` (refusal). In `frontend`'s sockets, a connection with retransmissions and data waiting (`ss -tnoi` in its network namespace). The CPU of the replica falls to what its probes cost.

**What changes it:** the circuit breaker of the mesh (E2b): Envoy balances each request and ejects a replica that fails, if it counts the failure as one. A refusal counts at once; a drop only if Envoy gives up before the deadline of `frontend` does ([E2b](experiment.md#experiments)). Without the mesh, the kind of failure matters more than the number of replicas: refusing costs ~1 s, a drop up to 15 min. A shorter wait for a hung connection would take keepalives in the gRPC clients, and the code is frozen.

**With the mesh** (mesh block): the same replica of two, now with the proxy choosing a replica for each request, so every fault hits half the calls, whichever replica it is on. Without retries (fault 19), for 90 s, with the deadlines of 1 s of fault 20, without the circuit breaker (C′) and with it (C, [`circuit-breaker.yaml`](../kustomize/components/resilience/circuit-breaker.yaml)):

| On one replica of two | C′: failed pages / the user | C: failed pages / the user | Ejections in C |
|---|---|---|---|
| Refusing its callers | 1322 / 417 requests with 503 | 19 and 21 / 5 and 7 with 503 | 2, the second when it came back after 30 s |
| Dropping in silence | 466, and 68 after / 20 with 503, each after 1 s | 30 / one with 503 | 3 |
| Frozen (C′ only, without the deadlines) | 141 / 4 requests with 504 or 503, each after 5 s: 30 s in all, until it was no longer ready | | |

- **The circuit breaker shows in the proxy, not in Kubernetes.** While the replica was out, the proxy of `frontend` marked it `failed_outlier_check` and counted `ejections_active: 1`, while the pod was ready and in the Service ([the note](notes/mesh.md#how-it-is-measured)). Each client decides on its own: `recommendationservice`, which also calls the catalog, has its own proxy and its own ejections.
- **An ejection costs a few requests, and so does each return.** Five failures in a row eject the replica, but the calls already in flight to it fail as well: ~15 per ejection for a refusal, ~6 for a drop, at this rate. After 30 s it gets requests again, fails, and is ejected for 60 s.
- **A frozen pod costs half as much.** Without the mesh, `frontend`'s connection stayed on it until the liveness probe restarted it (60.6 s); with it, the proxy stopped using it when it was no longer ready (~30 s), since it chooses among the ready pods for each request. Before that, half the calls waited until `frontend`'s deadline, some cut by `frontend` (`context deadline exceeded`, 504) and some by the proxy (`upstream request timeout`, 503), the race of fault 20.

So for E2b, H4c (whether the circuit breaker cuts the errors of a gray failure, C against C′) shows by a factor of 15 to 70 here. A refusal and a drop both get ejected, with the deadlines of fault 20.

**With Chaos Mesh** (its block): the partition of [`e2b-gray.yaml`](../chaos/e2b-gray.yaml), between one replica and its callers, for 90 s, drops in silence, always, at both ends. It did what the rule by hand did: the replica ready and in the Service, its probes passing, and in C both proxies of `frontend` with it as `failed_outlier_check` within 5 s. The load lost 30, 28 and 38 requests in C and 721 and 738 in C′, where the witness went on failing 17 and 19 s after the end, as in fault 20. With one replica (A and B) the witness lost every purchase for 90 s, and Kubernetes did nothing: the only replica was ready. It needs no label and no policy, works the same under the NetworkPolicies and `STRICT` of B and D, and goes on in about a second, where Cilium took ~30 s to apply a policy to a pod just labeled.

## 16. A Role that is too wide

**Provoked:** a Role that reads the Secrets and pods of the namespace and execs into pods ([`role-too-broad.yaml`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/lab/role-too-broad.yaml)), bound to the ServiceAccount of `productcatalogservice`, which doesn't call the API at all, with a fake Secret to read. The attacker is a pod with that ServiceAccount and the token Kubernetes mounts by default ([`api-client.yaml`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/lab/api-client.yaml)), as anyone who took over the catalog would have.

| The token of the catalog | What the attacker got |
|---|---|
| With no Role | 403 to list the Secrets: it may only ask who it is (`system:serviceaccount:boutique:productcatalogservice`) and what it may do |
| With the Role | The Secret (200, and its value in base64, which is not encryption); 403 for the Secrets of the whole cluster, since a Role is per namespace |
| With the Role, through an exec into `redis-cart` | Every cart, with its products and quantities |
| With the Role, under the NetworkPolicies of the shop | No answer from the API server: curl gave up after 5 s |
| No token in the pod (`automountServiceAccountToken: false`) | Nothing to send; the shop works the same (e2e Job, 51 of 51 checks) |

```sh
kubectl auth can-i --list -n boutique --as=system:serviceaccount:boutique:productcatalogservice
kubectl apply -n boutique -f kind/lab/role-too-broad.yaml
```

- **An exec doesn't go over the network of the pods.** It goes from the attacker to the API server, and from there to the kubelet of the node of `redis-cart`, which runs the command in its container. The NetworkPolicies of Redis never see it: the only network step is from the pod to the API server.
- **That is the step the deny-all closes.** A pod with no egress rule to the API server can't use its token at all. RBAC limits what the token can do; the NetworkPolicies, whether the pod can reach the API to try.

**Signals:** a RoleBinding to the ServiceAccount of a service that doesn't need the API (`kubectl get rolebindings -n boutique -o wide`), and its permissions with `kubectl auth can-i --list --as=...`. Who used it shows only in the audit log of the API server, which kind doesn't keep.

**Fix:** remove the Role, and take the token out of the pods that don't call the API: then a Role added later by mistake has no token to use. The ten services and `redis-cart` get `automountServiceAccountToken: false` in the security factor ([`security.yaml`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/lab/security.yaml)), and a Kyverno policy refuses a pod in B and D that mounts one ([`kyverno-policies.yaml`](../kustomize/policies/kyverno-policies.yaml)).

**The token of the Istio proxy** (security block of the mesh). With `automountServiceAccountToken: false`, the proxy still gets its certificate: Istio adds to each pod a token of its own, for the same ServiceAccount but for another audience (`istio-ca`, `istiod`'s), valid for 12 h and mounted only in the container of the proxy, not in the app's. Sent to the API server, the one of the catalog got 401 (not authenticated: the token is not meant for it), where a token of the same ServiceAccount for the API server gets 403 (authenticated, not allowed). Whatever Role the ServiceAccount had, that token opens nothing in the API. What it does open is a certificate of the mesh for that identity, from `istiod`: whoever reads it from the proxy's container can pass for the service inside the mesh, as the impostor of the [mesh with security note](notes/mesh-security.md) does by creating a pod with that ServiceAccount.

## 17. Pod Security Admission rejects the pods of a Deployment

**Provoked:** the `restricted` level enforced, version `v1.36`, on the namespace of the shop while it runs with the manifests, whose pods lack only the seccomp profile; then a pod-kill of `productcatalogservice`.

```sh
kubectl label --dry-run=server --overwrite ns boutique pod-security.kubernetes.io/enforce=restricted pod-security.kubernetes.io/enforce-version=v1.36
kubectl label ns boutique pod-security.kubernetes.io/enforce=restricted pod-security.kubernetes.io/enforce-version=v1.36
kubectl delete pod <productcatalogservice pod> -n boutique --grace-period=0 --force
```

**What Kubernetes did:** the label was accepted with a warning that the 11 pods of the shop break the level (`seccompProfile`), and every pod stayed: the level only applies when a pod is created. After the kill, the ReplicaSet tried again and again to create the replacement, and each one was refused: 14 `FailedCreate` in 2 min, closer together at first and further apart later. The Deployment stayed at `0/1`, with `ReplicaFailure=True FailedCreate`, and a `kubectl apply` of the same Deployment was accepted, with a warning (`would violate PodSecurity`).

**What the user saw:** 503 from the kill until the patch, 148.4 s, and it would have lasted until someone looked.

**Signals:**

- The events of the ReplicaSet: `Error creating: pods "productcatalogservice-..." is forbidden: violates PodSecurity "restricted:v1.36": seccompProfile (pod or container "server" must set securityContext.seccompProfile.type to "RuntimeDefault" or "Localhost")`.
- The counters of the API server: `pod_security_evaluations_total{decision="deny",mode="enforce",resource="pod"}` goes up with each try.
- A bare pod that breaks the level is refused at once, with a 403 to whoever created it.

**Fix:** the seccomp profile in the pod template ([`security.yaml`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/lab/security.yaml)): the new ReplicaSet created its pod at once, and the user was served again 12 s after the patch of the eleven Deployments. Before the label, the dry run, which names the pods that would break the level; and, for the manifests, `kubectl apply --dry-run=server` in a namespace with the `warn` label. Kyverno's policies refuse a Deployment that breaks them at `kubectl apply` ([security note](notes/security.md)), so this trap is particular to Pod Security Admission.

**The sidecar of Istio** (mesh block) brings the same trap with it. Without `istio-cni`, each pod of the mesh gets an init container, `istio-init`, that writes the redirection to the proxy, and for that it adds `NET_ADMIN` and `NET_RAW` and runs as root. A dry run of the watch pod, which meets `restricted`, in a namespace with the level and the sidecar: `violates PodSecurity "restricted:v1.36": unrestricted capabilities (container "istio-init" must not include "NET_ADMIN", "NET_RAW" ...), runAsNonRoot != true (...), runAsUser=0 (...)`. In B and D, a Deployment would be accepted and every new pod refused, as above. With `istio-cni`, a DaemonSet writes the redirection, and the pod's own containers run as user 1337 with no capabilities: the same dry run passed ([the note](notes/mesh.md#what-it-is)). It is installed in the four scenarios, decided.

## 18. The policy engine is down

**Provoked:** with the three Kyverno policies on the shop ([`kyverno-policies.yaml`](../kustomize/policies/kyverno-policies.yaml)), the only pod of Kyverno's admission controller killed at the same time as the pod of `productcatalogservice`, with `failurePolicy: Fail` and then `Ignore`; and Kyverno scaled to 0.

| Kyverno | Failure policy | The catalog's new pod | The user saw |
|---|---|---|---|
| Its pod killed; ready again 20 s later | `Fail` | Refused 11 times (`connection refused`, `no route to host`, and once after the 10 s timeout); created 1.7 s after Kyverno was ready | 503 for 27.2 s |
| Its pod killed | `Ignore` | Created at once, unchecked | 503 for 2.3 s |
| Its pod killed | `Ignore` | A pod with an image by tag got in; its PolicyReport said `FAIL` ~50 s later, and it kept running | — |
| Scaled to 0 | Either | Created at once, unchecked: Kyverno had deleted its webhooks on the way out | 503 for 2.2 s |

```sh
kubectl delete pod -n kyverno -l app.kubernetes.io/component=admission-controller --grace-period=0 --force
kubectl patch validatingpolicies.policies.kyverno.io <policy> --type=merge -p '{"spec":{"failurePolicy":"Ignore"}}'
kubectl scale deploy kyverno-admission-controller -n kyverno --replicas=0
```

- **A Kyverno that crashes keeps its webhooks.** The API server still calls it for every pod of B and D, and with `Fail` refuses what it can't check: no pod could replace the dead one while Kyverno restarted (20-30 s here; its readiness probe checks every 10 s). The other replicas of a service with two keep serving, but every pod-kill or rollout waits.
- **A Kyverno that stops on purpose removes them.** Scaled to 0, it deleted its webhook configurations, and from then on nothing was checked: the failure policy no longer applies. Its pod killed, with the Deployment still at one replica, kept them.
- **`Ignore` lets in, and reports later.** What got in while Kyverno was down stayed: the background scan of the reports controller marked it as failing, and nothing removed it. Against a Kyverno that hangs instead of refusing, the API server would wait the 10 s of the timeout for each pod before letting it in.

**Signals:** the `FailedCreate` events of the ReplicaSet: `failed calling webhook "vpol.validate.kyverno.svc-fail": failed to call webhook: Post "https://kyverno-svc.kyverno.svc:443/vpol/...": dial tcp ...: connect: connection refused`; the webhook histogram of the API server with `rejected="true"` (`apiserver_admission_webhook_admission_duration_seconds`); and `kubectl get validatingwebhookconfigurations` with no Kyverno in it, after a scale to 0.

**Fix (decided):** `failurePolicy: Fail`, with more than one replica of the admission controller (three in AKS, in the `sistema` pool, Task 13), so that a lost pod doesn't stop the admission; and Kyverno never scaled to 0 while B or D is under test. `Ignore` would make the security of B and D depend on Kyverno being up, without anyone seeing it.

## 19. Retries that hide a failing replica

**Provoked:** with the mesh, two replicas of `productcatalogservice`, one of them refusing its callers for 60 s (a reset to every connection into its port while its probes pass, [`kind/README.md`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#a-replica-that-refuses-or-drops-with-the-sidecar)), first with the retries Istio has by default, then with none.

| Retries | The user saw | Failed pages in 60 s | The proxy of `frontend` |
|---|---|---|---|
| Istio's default | Nothing failed; the median page went from 30 to ~76 ms | 3 | 3189 connections refused, 3240 retries, 3108 of them served by the other replica, 11 that ran out of tries |
| None | 503 on and off for the whole minute: 262 of ~600 requests | 852 | 1152 connections refused, each one an error |

- **Two layers of retries.** The proxy of the client retries a call twice on a failed connection, a refused stream, or an `Unavailable` or `Cancelled` answer, on another replica if there is one (`retry_policy` of each route in `config_dump`: `connect-failure,refused-stream,unavailable,cancelled,retriable-status-codes`, `num_retries: 2`). The proxy of the server retries twice towards its own app if the app resets the connection before it takes the request (`reset-before-request`).
- **The fault goes on; the user doesn't see it.** Half the calls still went to the bad replica, failed and were sent again: each page waited for it, about 2.5 times slower, and only failed when both tries did.
- **For the experiment,** they would hide what E2 and E2b inject, and not by the same amount in every scenario: with one replica there is nowhere else to retry.

**Signals:** in the proxy of the client, `upstream_rq_retry` and `upstream_rq_retry_success` going up with `upstream_cx_connect_fail`, and `rq_error` on one endpoint only in `clusters` ([the note](notes/mesh.md#how-it-is-measured)). Istio keeps none of these counters by default: [`istiod-values.yaml`](../values/istiod-values.yaml) keeps them.

**Fix (decided):** no retries in the whole mesh, in [`istiod-values.yaml`](../values/istiod-values.yaml): `defaultHttpRetryPolicy` with `attempts: 0` and an empty `defaultInboundHttpRetryPolicy`. It took no restart: every route lost its `retry_policy` a few seconds later, and the errors came back. Per service, it would take a `VirtualService` for each of the ten services in each scenario, and one left out would retry without anyone seeing it; a `VirtualService` that sets `retries` would bring them back for its routes, so none does.

## 20. The proxy only counts what it gives up on

**Provoked:** the same two replicas, one of them dropping its callers' packets in silence instead of refusing them, under four settings: without the circuit breaker (C′) and with it (C, [`circuit-breaker.yaml`](../kustomize/components/resilience/circuit-breaker.yaml)), each without and with a deadline of the proxy below `frontend`'s: 1 s to open a connection, for the whole mesh ([`istiod-values.yaml`](../values/istiod-values.yaml)), and 1 s per call to the catalog ([`timeout-catalog.yaml`](../kustomize/components/mesh/timeout-catalog.yaml)).

| | Failed pages during the fault | After it ended | The user | The proxy of `frontend` |
|---|---|---|---|---|
| C′, no deadline of its own (60 s) | 273 | 243 more, for 48 s | Pages that waited 5 s, then 504 | 230 requests cut at `frontend`'s deadline |
| C, no deadline of its own (90 s) | 228 | none | 504 or 503 after waits of 5 s, 4 times | 3 ejections, after 53 requests cut at the deadline |
| C′, deadlines of 1 s (90 s) | 466 | 68 more, for 17 s | 503 after 1 s, 20 times | 901 requests cut at 1 s |
| C, deadlines of 1 s (90 s) | 30 | none | One 503 | 3 ejections, after 16 requests cut at 1 s and 2 connections not open in 1 s |

- **Without a deadline of its own, the proxy races `frontend`.** `frontend` sends its remaining deadline with each call (`grpc-timeout`), and the proxy keeps to it, so both give up at the same moment. When `frontend` wins, the proxy only sees a cancelled request and counts nothing (`context deadline exceeded` in `frontend`'s logs, 504 to the user); when the proxy wins, it counts a failure, and `frontend` gets `Unavailable: upstream request timeout` (503). Five failures in a row eject the replica, so each ejection cost several waits of 5 s.
- **A silent replica outlasts the fault.** The packets of the proxy's connection to it were retransmitted further and further apart, and after the drop ended the connection stayed hung until the next retransmission: 48 s more of errors without a deadline of its own, 17 s with 1 s. Under the circuit breaker the replica was ejected meanwhile, and nothing used that connection.
- **A deadline below `frontend`'s ends the race.** At 1 s the proxy always gives up first and counts it: errors in 1 s instead of 5, and an ejection about a second after the fault starts.

**Signals:** `upstream_rq_timeout` and `upstream_cx_connect_timeout` in the proxy of the client; in `frontend`'s logs, `upstream request timeout` (the proxy gave up) against `context deadline exceeded` (`frontend` did).

**Fix (decided):** 1 s to open a connection in the whole mesh (`connectTimeout`, 10 s by default; a connection inside the cluster opens in about a millisecond), and 1 s for each call to `productcatalogservice` in a `VirtualService`, the same in the four scenarios: a successful call took ~1 ms, 22 ms the slowest in a hundred and 38 ms the slowest in a thousand, at 20 page loads a second. To check in AKS at the rate of the campaign, where the latencies will be higher. Chaos Mesh's partition drops (its block, fault 15), so without these deadlines E2b would measure this race.

## 21. The sidecar refused by the admission

**Provoked:** the security factor of B on the shop, as in the security block (Pod Security Admission at `restricted`, the three Kyverno policies, the `LimitRange` and a quota sized without proxies, [`security.yaml`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/lab/security.yaml) on the eleven Deployments), then the label of the Istio sidecar on the namespace and a restart of every Deployment, with the proxy as the chart of `istiod` leaves it: its image by tag, a limit of 2 CPU and 1 GiB. Then a pod-kill of `productcatalogservice`. Each time, only what the last refusal said was fixed, in the values of `istiod`.

| The proxy | The check that refused the pod | Its message, in the `FailedCreate` events of the ReplicaSet |
|---|---|---|
| As in the chart | The `LimitRange`, at most 1 CPU per container | `maximum cpu usage per Container is 1, but limit is 2` |
| A CPU limit of 1 | Kyverno, images by digest | `Policy require-image-digest failed: images must be pinned by digest: docker.io/istio/proxyv2:1.32.0, docker.io/istio/proxyv2:1.32.0` |
| And its image by digest | The quota, after three pods got in | `exceeded quota: shop, requested: limits.memory=1152Mi, used: limits.memory=6170Mi, limited: limits.memory=7Gi` |
| And a memory limit of 256 MiB | The quota | `exceeded quota: shop, requested: limits.cpu=1200m, used: limits.cpu=8775m, limited: limits.cpu=9` |

- **One refusal at a time, in a fixed order.** The API server checks the maximums of the `LimitRange` first, then Pod Security Admission, then the webhooks (Kyverno), and the quota last ([security note](notes/security.md)): the first one that says no is the only one heard, and each fix brought out the next. Pod Security Admission never refused: with `istio-cni`, the proxy runs as user 1337 with no capabilities (fault 17).
- **Twice in each pod.** The proxy and the init container that checks its redirection (`istio-validation`) run the same image and get the same resources: both broke each rule.
- **The Deployment passed, its pods didn't.** Kyverno checks the template of a Deployment when it is applied, and the template has no proxy: Istio adds it to each pod as it is created. The restart was accepted, and every new pod refused, as in fault 17.
- **The user saw nothing, until the pod-kill.** The new ReplicaSets couldn't create their first pod, so the old pods, without the proxy, kept serving. After the kill, the catalog's replacement went through the same admission: 503 for 15 min 24 s, until its pod got in. The Deployments only showed `ProgressDeadlineExceeded` after 10 min.
- **Half a mesh.** With the quota short, three services got in with their proxy and eight kept their old pods without it, for minutes.
- **The ReplicaSet tries less and less often.** After each fix, the next try came minutes later. Touching the ReplicaSet (`kubectl annotate rs <name> -n boutique retry=$(date +%s) --overwrite`) made it try at once.
- **A value `istiod` refused in silence.** `helm upgrade --set global.proxy.resources.limits.cpu=1` gives a number, and `istiod` only takes strings there: it logged `failed to create new values config: could not parse configuration values: json: cannot unmarshal number into Go value of type string`, and kept injecting the previous limit of 2. With `--set-string`, the next pod had the new one within seconds.

**Signals:** `kubectl get deploy -n boutique` with `UP-TO-DATE 0`; `kubectl get events -n boutique --field-selector reason=FailedCreate`; `ReplicaFailure=True` in the Deployment. A bare pod shows the first refusal at once, as a 403 to `kubectl`: `kubectl apply -n boutique --dry-run=server -l app=intruder -f isolation/e3-intruder.yaml` goes through the whole admission, the injection of the proxy included. Whether `istiod` took a change of its values: `kubectl logs -n istio-system deploy/istiod | grep 'update error'`.

**Fix (decided):** in [`istiod-values.yaml`](../values/istiod-values.yaml), the same in the four scenarios: the image of the proxy and of its init container by digest (the multi-arch index of `1.32.0`), and limits of 1 CPU and 256 MiB, as strings. The quota of [`quota-shop.yaml`](../kustomize/components/security/quota-shop.yaml) sized again with a proxy in each pod. The CPU limit was chosen from the throttling of `frontend`'s proxy, the busiest, at 20 page loads a second ([mesh with security note](notes/mesh-security.md)).

## 22. The proxy cut off from `istiod`

**Provoked:** the shop in B with the mesh, then the NetworkPolicies of the network block as they were ([`netpol-deny-all.yaml`](../kustomize/components/security/netpol-deny-all.yaml) and [`netpol-shop.yaml`](../kustomize/components/security/netpol-shop.yaml) without a rule to `istiod`), then a pod-kill of `productcatalogservice`.

- **At first, nothing.** The deny-all cut the stream of every proxy to `istiod` (`xdsproxy upstream terminated ... ->10.96.71.65:15012: read: connection timed out` in the log of `frontend`'s proxy), and the proxies kept their certificate and their last config: the shop served on.
- **The new pod never started.** Its proxy couldn't get a certificate (`failed to warm certificate: ... dial tcp 10.96.71.65:15012: i/o timeout`) and, as a native sidecar, held the app: `Init:1/2`, as the e2e Job in fault 13.
- **The other proxies didn't learn that the pod was gone.** `frontend`'s still had the IP of the dead pod as the one healthy endpoint of the catalog, and sent every call there: each failed after the 1 s of `connectTimeout` (`Unavailable ... upstream connect error or disconnect/reset before headers. reset reason: connection timeout`). The user saw 503.
- **With the rule back,** `frontend`'s proxy was connected to `istiod` again 1 s later, the new pod was ready at 3 s and the user was served at 3.4 s: 64.8 s of 503 in all.

Without `istiod`, nothing in the mesh learns of a change: a new pod, one that is gone, a new rule. The certificates, valid for 24 h, would not be renewed either.

**Signals:** a pod stuck at `Init:1/2` with its proxy not ready; in the proxy's log, `dial tcp <istiod>:15012: i/o timeout`; in the agent of Cilium, `drop (Policy denied) ... -> <istiod>:15012 tcp SYN` ([`kind/README.md`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#what-a-networkpolicy-drops)); in the proxy of a client, endpoints that no longer exist (`pilot-agent request GET clusters`, against `kubectl get pods -o wide`).

**Fix (decided):** one more NetworkPolicy in [`netpol-shop.yaml`](../kustomize/components/security/netpol-shop.yaml), `allow-istiod`: every pod of the namespace out to the pods of `istiod` on 15012, harmless without the mesh. Nothing else of the mesh needed a rule: proxy to proxy goes to the ports of the apps, which the shop's rules already allow, and the kubelet's probes, rewritten to the proxy's agent, come from the node. Prometheus needs its own rule into port 15090 of each proxy: `allow-prometheus`, fault 33.

## 23. A DestinationRule that turns mTLS off

**Provoked:** scenario D for `productcatalogservice` (two replicas, the circuit breaker of [`circuit-breaker.yaml`](../kustomize/components/resilience/circuit-breaker.yaml), mTLS `STRICT`), then the same `DestinationRule` with `tls: {mode: DISABLE}` in its traffic policy, as someone would copy it from an example; then the same without `STRICT`, as in A and C.

| | The user saw | `frontend`'s errors | Between the proxies |
|---|---|---|---|
| With `STRICT` (B and D) | 503 from 3 s after the change, 48.5 s, until it was undone; 888 failed pages in 30 s | `Unavailable ... reset reason: connection termination` | The catalog's proxy closed every connection: plain text, and its namespace demands mTLS |
| Without `STRICT` (A and C) | Nothing | None | 2220 calls of `frontend` in plain text in 20 s, `connection_security_policy="none"` in the catalog's proxy |

- **The client's proxy decides whether to encrypt.** With no `tls` in a `DestinationRule`, it uses mTLS whenever the other end has a proxy (auto mTLS); a `tls` setting replaces that choice for every call to the service.
- **With `STRICT` it breaks at once; without it, nobody notices.** The same file that stops the shop in B and D turns the encryption off in A and C, with no error anywhere.
- **The circuit breaker made it no better.** It ejected one replica of two, the most it may, and the other one failed the same way.

**Signals:** `reset reason: connection termination` in `frontend`'s errors; `upstream_cx_destroy_remote_with_active_rq` going up in its proxy; the `DestinationRule` itself (`kubectl get destinationrule -n boutique -o yaml | grep -A1 'tls:'`); without `STRICT`, only the label `connection_security_policy` of `istio_requests_total` in the proxy that is called ([`kind/README.md`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#the-mesh-with-the-security-factor)).

**Fix (decided):** no `DestinationRule` sets `tls` in any scenario, as no `VirtualService` sets `retries` (fault 19): mTLS is the mesh's choice, and `STRICT` the factor's.

## 24. An AuthorizationPolicy that blocks by mistake

**Provoked:** under the whole security factor with the mesh ([`authz-shop.yaml`](../kustomize/components/security/authz-shop.yaml)), the policy of `productcatalogservice` written with the full identities of its callers in the namespace of another scenario, as it would be copied from one overlay to the next: `cluster.local/ns/boutique-d/sa/frontend`, and the same for `checkoutservice` and `recommendationservice`.

- **The user saw 403 (forbidden),** 1 s after the change, on every page, for 31.3 s, until the right policy was back: served at once. A 403 says the user may not see the page, not that the shop is broken.
- **`frontend` logged it as a warning, not as an error.** Its message: `could not retrieve product: rpc error: code = PermissionDenied desc = RBAC: access denied`. A 4xx is a fault of the client to `frontend`, so a count of the pages that failed with an error, or of 5xx, saw nothing.
- **The proxy of the catalog counted each refusal:** `rbac.denied` of its inbound port, 392 in 25 s on one replica.

**Signals:** `RBAC: access denied` in the logs of the caller; `rbac.denied` in the stats of the proxy that is called (`pilot-agent request GET stats | grep rbac`), and `istio_requests_total` with `response_code="403"`. A TCP service, like `redis-cart`, has no 403: the connection is closed as soon as it opens (`Server closed the connection`), and `tcp.rbac.denied` counts it.

**Fix (decided):** the callers by the short name of their ServiceAccount (`serviceAccounts: [frontend]`), which the proxy reads in the namespace of the policy: the same file works in the namespace of each overlay, and kustomize never has to rewrite an identity. An e2e Job after every change to the policies, and a look at the `rbac.denied` of each proxy.

## 25. An image entry that matches nothing

**Provoked:** [`image-typo`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/lab/kustomize/image-typo/kustomization.yaml), an `images` entry over the base meant to give `frontend` another tag, written with the name of the service (`frontend`) where Kustomize wants the name of the image (`boutique/frontend`).

- **Kustomize generated it without an error or a warning,** and `frontend` kept the image of the base. On upstream's base, before this branch, the same entry left Google's image, public: any node would have pulled it and run the shop on Google's code.
- **The API server took it** (`configured`, in a server dry run): any well-formed image name is valid.
- **The user saw nothing.** The scenario runs a version that isn't the one intended, and no log says so.

**Signals:** none at run time. Before applying, `kubectl kustomize <dir> | grep image:` shows the image actually set, and `kubectl diff -k <dir> -n <namespace>` shows nothing where the image should have changed.

**Fix (decided):** the images of the ten services in one component that the base takes, the same for every scenario ([`images-ghcr`](../kustomize/components/images-ghcr)), which a script writes. CI checks that every image of B and D is one that the CD signed. In B and D, Kyverno's policy of images by digest also refuses what an entry missed.

## 26. A patch that misses its target

**Provoked:** two patches over the base, meant to add `REQUEST_TIMEOUT` to `frontend`.

- **The name of the container misspelled** ([`patch-container-typo`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/lab/kustomize/patch-container-typo/kustomization.yaml)): `frontend` where the container is `server`. Kustomize merges the containers of a pod by name, so it added a second container, first in the list, with only the variable, without a word. The API server refused the Deployment: `spec.template.spec.containers[0].image: Required value`, already at `kubectl diff -k` and in a server dry run. Nothing reached `frontend`.
- **A target that matches nothing** ([`patch-target-typo`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/lab/kustomize/patch-target-typo/kustomization.yaml)): `target: {kind: Deployment, name: frontent}`. Kustomize applied it to no object and said nothing; the API server had nothing to refuse, and `kubectl diff -k` showed nothing. The same patch with the name inside it, and no `target`, fails the render: `no resource matches strategic merge patch "Deployment.v1.apps/frontent.[noNs]"`.

**What the user saw:** nothing, in both: the change simply isn't there.

**Signals:** the first one, the error of the API server before anything is applied. The second one, none: only the render (`kubectl kustomize <dir> | grep REQUEST_TIMEOUT`) or a diff with nothing where a change was expected.

**Fix (decided):** each patch names its object inside the patch, which fails the render if it doesn't exist; a patch for every Deployment uses a `target` by kind alone. CI looks in the render of each overlay for what each factor has to put there, and only there (`holds`, in [`check.sh`](../ci/check.sh)).

## 27. A label added to the selectors

**Provoked:** [`selector-label`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/lab/kustomize/selector-label/kustomization.yaml), the base with a label `scenario: lab` on every object, selectors included (`labels` with `includeSelectors: true`, what the old `commonLabels` did), applied over the base already running in a namespace of its own, at 20 page loads a second.

- **The API server refused the 11 Deployments:** `spec.selector: Invalid value: ... field is immutable`. The selector is how a Deployment knows its pods, so it can't change.
- **`kubectl apply` went on with the other objects:** the 10 ServiceAccounts and the 12 Services took the change, and a Service's selector can change. No running pod had the new label, so every Service was left with no pod behind it.
- **The user saw 504 (gateway timeout)** 2 s after the apply, as `frontend` waited out its 5 s deadline on services that no longer answered, and then no answer at all, once `frontend`'s own Service was empty too (a timeout, then `connection refused`).
- **Back once the base was applied again,** and 200 7.2 s later (504 meanwhile: `frontend` getting its connections back): 23 s of failure with the fix 18 s after the mistake. In a first try, on a copy of the shop deployed by hand, 50 s with the fix 34 s after, of which 18 s reconnecting.

**Signals:** in the output of `kubectl apply`, an `Invalid` per Deployment among the `configured` lines; a Service whose selector has the new label (`kubectl get svc frontend -o jsonpath='{.spec.selector}'`) and no endpoints (`kubectl get endpointslices -l kubernetes.io/service-name=frontend`). `kubectl apply --dry-run=server -k` shows both sides before anything changes: the Deployments refused, the Services `configured`.

**Fix (decided):** no label of the overlays goes into a selector: the namespace already tells the scenarios apart, and a label that only marks objects goes with `includeSelectors: false`, as in [`kind/watch`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/watch/kustomization.yaml). A server dry run before applying an overlay. Changing the selector of a running Deployment for real takes a new Deployment, or deleting it first, with its outage.

## 28. A name inside an object that the namespace doesn't reach

**Provoked:** [`host-full-name`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/lab/kustomize/host-full-name/kustomization.yaml), scenario A with the deadline of the catalog ([`timeout-catalog.yaml`](../kustomize/components/mesh/timeout-catalog.yaml)) written with the full name of the Service of the shop deployed by hand, `productcatalogservice.boutique.svc.cluster.local`, as the proxy's stats print it in that namespace.

- **No one complained.** Kustomize moved the VirtualService to `boutique-a` and left the name inside it as it was; the API server took it (`configured`, in a server dry run), and `istiod` pushed it to the proxies with only lines of info in its log.
- **The catalog of the scenario was left without its deadline.** In the proxy of `frontend`, the route to the catalog of `boutique-a` had none (`0s`), and the route to the catalog of `boutique` got the 1 s: the rule of the scenario now acts on another namespace, on whatever pods with a proxy call it.
- **The user saw each failure cost 5 s instead of 1.** With the one replica of the catalog dropping its packets for 20 s: each page waited out `frontend`'s deadline and failed, 504 (gateway timeout) or 503 (service unavailable) by turns: five pages of the watch in the 25 s until it was served again. With the right rule, a 503 after 1 s each: 24 pages in 26 s. The difference matters where there are two replicas: the proxy only counts as a failure what it gives up on, so without the deadline the circuit breaker of C and D can't eject a replica that drops (fault 20: 466 failed pages instead of 30).

**Signals:** none at run time. The route of the catalog in the proxy's `config_dump` (`timeout`), and the hosts in the render (`kubectl kustomize <overlay> | grep host:`).

**Fix (decided):** short names in every rule, which Istio reads in the namespace of the rule (`productcatalogservice`, as `serviceAccounts: [frontend]` in fault 24): the same file is right in every scenario.

## 29. A service left out of the requests and limits

**Provoked:** [`resources-forgotten`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/lab/kustomize/resources-forgotten/kustomization.yaml), scenario B with the requests and limits of `adservice` missing from the security component ([`resources.yaml`](../kustomize/components/security/resources.yaml)), as when its patch is left out.

- **The render was valid; Kyverno refused the Deployment,** already at `kubectl diff` and in the server dry run: `every container must set CPU and memory requests and limits`. Kyverno checks the template of the Deployment, and the `LimitRange` doesn't fill a template, only the pods created from it.
- **Over B running, nothing changed:** the old Deployment of `adservice` stayed, with its values. **Created from scratch,** as the campaign does, `kubectl apply -k` applied everything else and `adservice` never existed: its Service had no pod behind it.
- **The user saw 200 every time,** pages with no ads. `frontend` logged 1440 warnings in 3 min (`failed to get ads ... no healthy upstream`), and the e2e Job failed one check of 27, `product shows an ad for its category`.
- **Had it got in,** with Kyverno's label taken off the namespace for a moment, the `LimitRange` would have given it its defaults: 100m and 64 MiB reserved, 200m and 128 MiB at most. `adservice` was ready in 33 s (31 with its own values), used 68 MiB at 20 page loads a second and 79 MiB at 50, and its limit held it back in 6-8 % of the periods, without losing an ad. Enough at these rates, with little room.
- **In A and C, nothing would notice:** their containers have no requests or limits anyway.

**Signals:** the refusal of Kyverno in the output of `kubectl diff`, of a server dry run or of `kubectl apply`; a Service with no endpoints; the warnings of `frontend`; the check of the ads in the e2e Job.

**Fix (decided):** each Deployment carries its own values, in one patch per Deployment that names it. CI fails if a container of B or D lacks a request or a limit (`kube-linter`), and a server dry run goes before each apply. The defaults of the `LimitRange` are only for the bare pods of the tests (the intruder, the noisy neighbor).

## 30. Two replicas of the carts' database

**Provoked:** [`replicas-everywhere`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/lab/kustomize/replicas-everywhere/kustomization.yaml), scenario C with its two replicas given to every Deployment by kind alone, the rule for what goes to all of them, which reaches `redis-cart` too; created from scratch, as the campaign does.

- **Kustomize, the API server and the probes took it.** In the server dry run, the only real change was `redis-cart` from 1 replica to 2, `configured` (each PDB also showed `configured`, unchanged: `kubectl diff` showed nothing on them). Both Redis were ready.
- **Each replica of Redis was an empty Redis of its own.** The proxy of each replica of `cartservice` sends its commands to one of them, chosen when it connects.
- **The user's cart failed, sometimes.** In 3 of 5 runs of the e2e Job, two checks of the cart failed: `cart adds up the same product` and `the order empties the cart`, the add on one Redis and the read on the other. In the other two, both replicas of `cartservice` had chosen the same Redis, and every check passed. The watch saw 200: a product page doesn't show what is in the cart.

**Signals:** none from Kubernetes. Two pods of `redis-cart`; the carts in only one of them (`redis-cli DBSIZE`); the e2e Job, only some of the time.

**Fix (decided):** the patch of the two replicas, the spread and the pause picks the ten services that keep no state by leaving out `redis-cart` in its target (`labelSelector: app!=redis-cart`). The rule of the overlays, revised: a target by kind alone only for what every Deployment needs, as the pod side of security; what goes to all but one says its exception in the target. CI notices a second `redis-cart`: `kube-linter` counts the Deployments with two replicas.

## 31. A field that leaves git and stays in the cluster

**Provoked:** the requests and limits left the base for the security component. Against the shop deployed by hand, `kubectl diff -k kustomize/base -n boutique` still printed nothing, although the base no longer has them. To see why, in scenario C, `frontend` written with requests and limits first by `kubectl apply` and then by `kubectl replace`, and each time the overlay of C applied again.

- **Written by `apply`:** `kubectl diff -k` of C showed the requests and limits going away, and the apply removed them.
- **Written by `replace`:** `kubectl diff -k` showed nothing, and the apply left them, with only a warning: `missing the kubectl.kubernetes.io/last-applied-configuration annotation`.
- **Why:** `kubectl apply` keeps what it applied in an annotation of the object, and removes only a field that was there and is no longer in the file. A field that `replace`, `create`, `edit`, `set` or `patch` wrote is not its own, and stays. The shop by hand was last written by `kubectl replace` (its `managedFields`), the way the labs put it back to git.
- **What the user would see:** nothing. The scenario would run with a limit that isn't in git: C with the `frontend` of B, throttled at 50 page loads a second (fault 7), and the comparison of the factors would no longer compare what git says.

**Signals:** the warning of `kubectl apply`; `kubectl-replace` among the managers of the object (`kubectl get deploy <name> -o jsonpath='{.metadata.managedFields[*].manager}'`); the field in the live object and not in the render.

**Fix (decided):** the namespaces of the scenarios are only written by `kubectl apply -k` of their overlay (and by Argo CD, Task 13), never by `replace`, `edit` or `set`; to bring one back to git, `kubectl delete -k` and apply again, which also starts Redis empty. `kubectl replace` stays for the shop by hand only. Argo CD doesn't see such a field either, nor does it help to have it apply from the server side; `Replace=true` removes it at the next sync, which nothing asks for (fault 43). Redeploying does.

## 32. A pod that tolerates a pool but isn't sent there

**Provoked:** the cluster in its three pools, as AKS will have them (Task 7): one worker labeled `pool=sistema` with no taint, one `pool=carga` and two `pool=app`, each tainted with its pool (`NoSchedule`). The shop by hand with the toleration of `app` and without the `nodeSelector` that sends it there; then node-exporter, the DaemonSet that measures each node, without its tolerations.

- **Without either, the shop went to `sistema`.** The manifests as they were in git, with no toleration: the 11 pods on the one worker without a taint, next to Prometheus and Grafana. Nothing refused them.
- **With the toleration alone, 2 of the 11 went to `sistema`:** `frontend` and `shippingservice`; the other 9 to the two `app` nodes. The toleration only lets a pod onto the tainted nodes; the untainted one is still a candidate, and the scheduler scored it higher for those two.
- **No one noticed.** The 11 Deployments `1/1`, the e2e Job 78 of 78 checks, and no event about the placement: only `kubectl get pods -o wide` showed it. In AKS those two pods would share a VM with Prometheus, and the measurement of the shop would include the tools that measure it.
- **The DaemonSet without tolerations said 1 of 1.** A DaemonSet counts as desired only the nodes it can run on: node-exporter went to `sistema` alone (the control plane has its own taint), `kubectl get ds` gave 1 desired, 1 ready, and Prometheus 1 target up and 0 down, while the two nodes of the shop and the one of k6 went unmeasured. With the chart's default (any `NoSchedule` taint tolerated), 5 of 5.

**Signals:** `kubectl get pods -o wide` against the label of each node (`kubectl get nodes -L pool`); a DaemonSet's desired count against the number of nodes; `count(up{job="node-exporter"})` against `count(kube_node_info)`.

**Fix (decided):** every pod of the shop takes both, the toleration of `app` with its value and a `nodeSelector` on `pool: app` (a toleration with `operator: Exists` would let it onto `carga` too): in the base of the six overlays, as one patch for every Deployment. The k6 pods (watch, load, e2e) take those of `carga`. A DaemonSet that must run on every node tolerates every `NoSchedule` taint, as node-exporter, Cilium and `istio-cni` do. The agent of Chaos Mesh only goes to `app`, where the pods to break are, with its toleration and its `nodeSelector` ([`chaos-mesh-values.yaml`](../values/chaos-mesh-values.yaml)); without them it said 1 of 1 from `sistema`, and no network fault reached the shop (fault 39). The one that has every image on its node before a campaign begins carries both too, with the pool of each (fault 56).

**With the pools, CoreDNS has two candidate nodes:** the control plane and `sistema`. `kubectl rollout restart` put both new replicas on `sistema`: the old ones, still terminating on the control plane, counted for the anti-affinity, a preference only. Deleting one of the two is what separates them: its replacement is placed while the other one is there, and goes to the other node. `up.sh` did it until 2026-12-22.

## 33. A target Prometheus can't read

**Provoked:** scenario B, with the security factor, deployed before the NetworkPolicies of its component let Prometheus in; then scenario C, without that factor, with the watch and load pods, whose own NetworkPolicy closes every way in.

- **Prometheus kept every proxy of B down.** The 13 targets (the 11 pods of the shop, the watch and the load), each with `context deadline exceeded`: the deny-all of B drops the scrape without an answer, and Prometheus gives up after 10 s.
- **A query of B came back empty, with no error.** The calls of B per service: `success`, 0 series. A dashboard shows "No data", the same as for a scenario that isn't deployed.
- **The only other trace was in Cilium:** ~6 dropped packets a second on the two nodes of the shop, with no pod or namespace.
- **In C the shop was read, and its user wasn't.** The watch and load pods bring a NetworkPolicy for the deny-all of B and D, with no rule in: in C, where nothing else closes them, it closed their proxies to Prometheus. The failures of the user who watches came back empty while the watch logged 503s.
- **After the rule, 13 of 13 up** within a scrape, and the calls of B per service appeared (frontend ~18 a second at that moment, the catalog ~87).

**Signals:** `up == 0` per target, and its error in the targets page (`context deadline exceeded` is a drop; `connection refused`, a port with nothing behind); dropped packets in Cilium on the nodes of the targets. No alert: there is no Alertmanager.

**Fix (decided):** `allow-prometheus` in [`netpol-shop.yaml`](../kustomize/components/security/netpol-shop.yaml), for every pod of B and D: in from the pods of Prometheus in `monitoring`, on 15090 only, the port the proxy serves itself, outside mTLS and the `AuthorizationPolicy`. The same rule in the NetworkPolicy of the watch, load and e2e pods, and in that of the namespace `k6` ([`k6/netpol.yaml`](../k6/netpol.yaml)). The export lists every query with the number of series it gave, so a query with 0 where a scenario ran shows.

**With the witness of k6 (Task 12):** in D, where a pod-kill cost the witness nothing, k6 counted 0 failed page loads and the rule of its proxy came back empty: the series of a failed answer only exists after the first one. The dashboard showed "No data" for the proxy next to 0 for k6. The rule now gives 0 while the witness runs (`or namespace:witness_requests:rate1m * 0`), as the rules of k6 do; the next run gave 0 in every source.

## 34. A query that comes back empty or too low

**Provoked:** with a scenario running and its load, the queries of the experiment written the common way, against what the watch pod saw in the same minutes: a pod-kill of the catalog in B and in A (one replica) and in C (two), a replica of the catalog refusing its callers in C, and the intruder against `redis-cart` in B.

- **A window too short is empty.** The calls per second to `frontend` over 15 s: `success`, no series; over 30 s or 1 min, ~28 a second. With a scrape every 15 s, a window of 15 s holds one sample, and a rate needs two.
- **A failure that is over within a scrape counts 0.** After the pod-kill in B, the calls of `frontend` to the catalog without a replica (128 with no healthy replica, 3 cut, 2 timed out) gave `increase()` 0 over the minute; the watch had seen 4.4 s of 503. Each answer code is a series of its own, born with the failure: its first sample already holds every failed call, and `rate()` and `increase()` only count what a series grows between two samples. The same with the intruder: 23 packets dropped on its node, in a series of Cilium born with them, and no rate at all.
- **A sum before the rate invents a peak.** With one of the two replicas of the catalog of C killed, `rate(sum(...))` of its calls reached ~1,090 a second against ~135 real: the counter of the dead replica leaves the sum, which drops, and Prometheus takes the drop for a restart of the counter and adds everything that is left. `sum(rate(...))`, the rate of each series first, stayed at ~135.
- **A state sampled every 15 s misses a short outage.** The ready replicas of the catalog of A never showed 0 in its 6 minutes, though it had none for ~3 s.
- **A source that sends late is read too early** (Chaos Mesh block). k6 pushes what it measured every 5 s, and a rule is evaluated at this very moment: it misses the last seconds, and the next evaluation doesn't go back for them. Invisible in an outage of 4 s, over the 90 s of a gray failure the curve of failures added up to 173 page loads of the witness, of 180, with the counter itself at 180. The proxies, which Prometheus reads, gave 180.
- **And so is one that is read late** (isolation block). The kubelet looks at each container every 10 to 20 s, and Prometheus gets each reading up to 23 s after it was taken. The CPU of a noisy neighbor that its limit kept at 0.20 was recorded as 0.20, 0.11, 0.16 and 0.20; the same query, asked an hour later, gave 0.20 the four times. Every CPU of the dashboards and the CSV since the first block of observability was a bit low, the same in the four scenarios.
- **A container without a CPU limit has no throttling:** the apps of A and C have no series, and a comparison of throttling with B would drop them without a word.

**Signals:** none from Prometheus, which answers `success`. A number that doesn't match the user's (the watch, k6); a dashboard with "No data" where something ran; a series count of 0 in the manifest of the export.

**Fix (decided):** every rate over 1 min, four scrapes (and Grafana told the scrape interval, so that its own windows never go below it); always the rate of each series first, then the sum; the failures and the dropped packets counted as the value now minus the value a minute ago, a missing series counting as 0: 133 for the catalog after the pod-kill of B, and 25 failures of the user in A, the same 25 the watch logged; the throttling of a container without a limit as 0; the recovery from the pod's own timestamps, not from its state every 15 s ([ADR 0002](adr/0002-metric-time-to-ready.md)); the rules of k6 evaluated 15 s in the past (`query_offset`), when everything has arrived: then every source gave the same 178; those of the containers, 30 s in the past; every rule kept per scenario, buckets summed per scenario and service before a percentile, so that two scenarios never blend in one number. All of it written once, in [`observability/rules.yaml`](../observability/rules.yaml), which the dashboards and the export read.

## 35. A load with fixed users that misses the worst moments

**Provoked:** scenario A, with the mesh and one replica per service, under two loads at once of the same mix of pages ([`k6/lib/mix.js`](../k6/lib/mix.js)), 30 s of warm-up and 2 min of measurement each: one at a constant arrival rate, 20 page loads a second whatever the shop's latency ([`k6/load.js`](../k6/load.js)); the other with 10 fixed users, each loading a page and waiting 0.5 s before the next, ~20 a second when the shop answers at once ([`fixed-vus.js`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/k6/lab/fixed-vus.js)). Once with a pod-kill of the catalog; once with the catalog frozen for 10 s (`kill -STOP` of its process, [freeze a pod](https://github.com/pgr866/microservices-demo/blob/e6da8edb/kind/README.md#freeze-a-pod)).

- **With the pod-kill, both saw the same.** 61 and 60 failed pages (503, no replica could answer), a p95 of 38 and 41 ms. The 503 came at once: the fixed users got their answer as fast as ever, and went on asking at their pace.
- **With the freeze, the fixed users saw a shop almost unharmed.** Each page that needed the catalog waited for the deadline of the proxy (1 s) and failed. The constant rate kept asking 20 pages a second, all of them slow: a p95 of 1,002 ms and 157 failed pages. The fixed users, each stuck on its page, asked ~7 a second instead of 20: a p95 of 49 ms and 59 failed pages, 2.7 times fewer.
- **The difference is what was never asked.** The fixed users measured the shop at the moments they could ask, and the moments it hung were the ones they couldn't: coordinated omission, the load generator coordinating with the system it measures. Only the p99 (1,005 ms) gave the freeze away.
- **Even the constant rate dropped 13 page loads** that it never sent: it had 10 virtual users ready, needed ~20, and created the rest too late (fault 36).

**Signals:** fewer requests sent while the shop was slow (the request rate drops in the same minutes as the latency rises); a p95 that stays low while the p99 jumps; a different count of failures from two generators for the same fault.

**Fix (decided):** the load and the witness of the campaign ask at a constant arrival rate, the same in the four scenarios (an open model), as AGENTS.md had set; the witness is an open model too, a new user every 0.5 s. The load with fixed users was only the lab of this fault, and was deleted on 2026-12-23. A fault that fails at once (a pod-kill with the mesh) hides nothing either way; one that hangs (a gray failure that drops packets, E2b) needs the open model.

## 36. The load generator as the bottleneck

**Provoked:** the load of the campaign ([`k6/load.js`](../k6/load.js)) as a Job in the namespace `k6` ([`k6/run.sh`](../k6/run.sh)), against scenario A, at 50 page loads a second for 1 min after 20 s of warm-up: with 1 CPU (the baseline), with 0.1 CPU, and with a single virtual user (VU); then the calibration ([`k6/calibrate.js`](../k6/calibrate.js)) with steps up to 300 page loads a second and 1 GiB of memory.

- **With 1 CPU, k6 used 0.06 of it.** A p99 of 38 ms, the same that its own proxy saw (~49 ms, from its buckets of 25 and 50 ms), and 0 iterations dropped.
- **With 0.1 CPU, the shop seemed to get slower, and nobody said so.** k6 sent every page (0 dropped), but its limit throttled it in 6 % of its periods: it read each answer late and counted the wait as the shop's. Its p99 went from 38 to 101 ms, its slowest page from 70 to 200 ms; its proxy saw a p99 of ~62 ms. No warning from k6.
- **With one VU, the shop seemed faster.** A VU runs one page at a time: one could send ~40 a second of the 50 asked. k6 dropped 1,366 of 3,001 page loads (45 %) and logged `Insufficient VUs, reached 1 active VUs and cannot initialize more`; the shop, with half the load, answered with a p95 of 37 ms, as if nothing. Only the log of k6 and its count of dropped iterations told.
- **VUs created on demand come too late.** With 10 VUs ready and a ceiling of 240, a freeze of 10 s at 20 a second needed ~20: k6 created them while the iterations came due, and dropped 13 (fault 35).
- **Too many VUs up front killed k6.** The calibration created before starting the VUs of its last step for a stall of 5 s, 2,100, ~1.5 GiB: the kernel killed it for lack of memory 5 s after it started (`OOMKilled`, exit code 137), with nothing in its log and no summary. Each VU took ~0.7 MiB (300 VUs, 223 MiB).

**Signals:** k6's count of dropped iterations, and its warning; the CPU of the k6 container against its limit, and its throttled periods; the latency of k6 against that of its own proxy; the rate of requests at `frontend` against the rate asked; how the container of k6 ended (`OOMKilled`).

**Fix (decided):** k6 gets fixed resources, the same in the four scenarios: 1 CPU and 1 GiB for the load, 0.25 CPU and 256 MiB for the witness (it reserved all of it, and since [ADR 0017](adr/0017-three-machines-in-aks.md), 0.25 and 0.1 of that CPU), in a pod of its own so that the load can't slow it down. The load and the witness create up front every VU that a stall up to frontend's deadline needs (rate × (5 s × requests per iteration + 1); 10 s since fault 75), and no more, so that none is created during the run: with 1 GiB, up to ~110 page loads a second. The calibration creates those of a latency up to 1 s (the p95 at which it stops), twice that on demand. A run with dropped iterations is not valid ([`k6/collect.py`](../k6/collect.py) says so); `run.sh` keeps how the k6 container ended; and the calibration checks that k6 wasn't throttled (fault 38). The dashboard of the witness shows the iterations dropped and the CPU and throttling of k6.

## 37. A percentile of k6 that Prometheus can't add up

**Provoked:** two loads of the campaign at once against scenario A, 20 page loads a second each, 30 s of warm-up and 3 min of measurement, with the catalog frozen for 5 s at 1.5 min. Both push their metrics to Prometheus (remote write): one with the latency as a native histogram, as decided; the other as k6 does by default, with the percentiles it computes itself (`K6_PROMETHEUS_RW_TREND_STATS`). Their exact summaries: a p95 of 43 and 45 ms, a p99 of 1,003 ms, 75 and 80 failed pages.

- **k6's own p95 is one series per page, method and answer code:** 25 series for one run. A dashboard that wants "the p95" averages them, and the average of percentiles is the percentile of nothing.
- **Before the fault the average said 28 ms; the p95 was 37 ms.** The pages with fewer requests weigh as much as the busy ones.
- **After the fault it said 668 ms until the end of the run.** The series of the 503 and 504 answers hold p95s of 1 to 2 s, and k6 computes each over every request since the run started: they never come down. The p99 of the product pages that worked went from 66 ms to 478 ms with the freeze, and was still 94 ms 2 min later, diluted by every new request but never forgetting the slow ones.
- **The native histogram gave the truth over any window.** The p95 of the last minute: 37 ms, then 1,016 ms for the minute that held the freeze, and 37 ms again 75 s after it. Over the whole run, adding its buckets: 43.0 ms, where the exact summary of k6 says 43.4.
- **k6's `http_req_failed` rate has the same flaw:** one series per answer code, each always 0 or always 1; their average is the share of codes that fail, not of requests.

**Signals:** none: every query answers. A percentile that never comes down after a fault; a p95 lower than the median of the busiest page; a number that differs from the summary of the run.

**Fix (decided):** k6 sends its latency as a native histogram (`K6_FEATURES=native-histograms`): buckets ~9 % apart, which Prometheus adds per scenario and run before the percentile, over the last minute in the recording rules; failures counted from the counter of requests by `expected_response`, not from k6's rate. The exact numbers of a run are those of its summary (`k6/collect.py`); a percentile is never averaged, over pages, runs or scenarios. The analysis compares per-run percentiles from the summaries, each run one observation.

## 38. The shop saturated by one thread of a proxy

**Provoked:** the calibration ([`k6/calibrate.js`](../k6/calibrate.js)) against scenario A, with the mesh and one replica per service: the load of the campaign in steps of 20 page loads a second, 2 min each, up to 240, the CPU of every container from cAdvisor over the last 85 s of each step. Then the same steps with the proxy of frontend given two worker threads (`proxy.istio.io/config: '{"concurrency": 2}'` on its pod template).

- **The latency rose long before anything failed.** A p95 of 33 ms at 20 page loads a second, 43 ms at 100, 61 ms at 120, 86 ms at 140, 422 ms at 220, over 1 s at 240. Not one request failed; k6 dropped none.
- **Nothing looked full.** No container was throttled by its CPU limit; k6 used 0.19 of its CPU; the machine had 2 of its 8 CPU idle. The CPU of the shop grew with the rate up to 100 page loads a second and then hardly (from 3.1 CPU at 120 to 4.1 at 220).
- **One part had stopped growing: the proxy of frontend, at ~0.9 of a CPU.** Every page comes in through it, and every call of frontend to the other services goes out through it, ~10 per page. Envoy sizes its worker threads by its CPU limit: with a limit of 1, one thread (`concurrency 1` in its `server_info`), and one thread can't use more than one CPU. Its CPU went 0.62 at 100, 0.71 at 120, 0.79 at 140, 0.89 at 220, while the latency of frontend as that proxy saw it went from 17 to 275 ms and that of the services behind it hardly moved.
- **Two threads moved the knee little.** The proxy then reached its limit of 1 CPU and was throttled in 76 % of its periods at 220; the p95 at 140 went from 86 to 62 ms, at 180 from 178 to 135 ms, still over twice that of the first step.

**Signals:** a latency that grows with the rate while no container is throttled and none is at its limit; the CPU of one container that stops growing while the rate goes on; the latency of one service as the caller's proxy saw it against the callee's; `pilot-agent request GET server_info` for the threads of a proxy.

**Fix (decided):** none for the campaign: the proxy of frontend, its limit of 1 CPU and its single thread are the same in the four scenarios, so the comparison holds, and the rate of the campaign is 60 % of the saturation they set (ADR 0006). The calibration criterion is on latency, which caught it; the checks of each step include the CPU of each container, not only its throttling. In AKS, with 2 CPU per node of `app`, the calibration says what saturates there.

## 39. An experiment that reaches no pod

**Provoked:** the pod-kill of E2 ([`chaos/e2-pod-kill.yaml`](../chaos/e2-pod-kill.yaml)) with the label of its selector misspelled, with a namespace that doesn't exist in the selector, and as it is in a namespace that isn't open to Chaos Mesh (the shop by hand); and the gray failure of E2b with the agent of Chaos Mesh missing from the nodes of the shop (its DaemonSet without the toleration and the `nodeSelector` of `app`).

- **`created`, every time, and nothing happened.** A field or a value misspelled is refused (`unknown field "spec.selector.labelSelector"`, `Unsupported value: "uno"`); a name that exists nowhere is as valid as any other. The status said `Selected: False`, and an event `no pod is selected`. That the namespace wasn't open was only in the log of the controller.
- **It was still armed.** In a lab namespace, opened afterwards, the experiment did nothing for 20 s; then the controller restarted, looked at every object again, and killed a pod. An experiment that reached no one isn't over: it is still to be done.
- **Without the agent, the fault came late.** The DaemonSet said 1 of 1, from `sistema`. Each pod of the partition failed with `cannot find daemonIP on node boutique-worker3`, only in the status, with `Selected: True` and `AllInjected: False`. The controller kept trying, and when the agent was back the partition went on, ~50 s late, and ended 90 s after the object was created: its duration had been running all along.
- **A pod-kill doesn't need the agent:** the controller does it through the API, and killed its pod with no agent on the node.
- **No label at all is the opposite:** with an empty selector and `mode: all`, the three pods of a lab namespace died.

**What it would cost:** a run with no fault, whose recovery time is 0 s and whose failures are none, as in the best of the scenarios.

**Signals:** the conditions of the experiment (`kubectl get networkchaos <name> -o jsonpath='{.status.conditions}'`): `Selected` and `AllInjected`; its events; the pods of the DaemonSet against the nodes of the shop.

**Fix (decided):** [`chaos/inject.py`](../chaos/inject.py), which every run uses: `AllInjected` within 15 s of creating it, or the run is not valid; and it is deleted whatever happens.

## 40. One experiment, five pods killed

**Provoked:** Chaos Mesh with a single controller and without the election of a leader, which seemed useless with only one; an experiment that had picked no pod, in a lab namespace opened afterwards (fault 39), and the controller restarted.

- **Five pods killed in 0.2 s** by a `pod-kill` with `mode: one`: the one there was, and each of its replacements as it was created. The status of the experiment only named the last.
- **It kills first, and writes it down afterwards.** The controller deletes the pod, and then updates the experiment to say so. That update goes through the webhook that validates the objects of Chaos Mesh, which is the controller itself, and the Service of a pod just started doesn't send it anything for a moment: `failed calling webhook "mpodchaos.kb.io"`. With nothing written, the next attempt starts from the beginning, with another pod.
- **With the election of a leader, one.** The new controller waits for the lease of the old one, up to 15 s, before it does anything, and by then its webhook answers: one pod killed, in a rollout and when its pod was deleted.

**What it would cost:** in E2, a service that loses its pods over and over counts as a slow recovery of the scenario.

**Signals:** the `apply chaos` lines of the controller for one experiment, more than the pods it names; `SuccessfulCreate` events of the ReplicaSet, one per kill.

**Fix (decided):** one replica with the election on, the default of the chart ([`chaos-mesh-values.yaml`](../values/chaos-mesh-values.yaml)). And no experiment is left waiting for a restart: `inject.py` deletes it.

## 41. A gray failure that Kubernetes sees

**Provoked:** the partition of E2b without its `target` ([`e2b-no-target.yaml`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/chaos/lab/e2b-no-target.yaml)): the replica drops everything it sends, to anyone. In C′ (two replicas, no circuit breaker), with the load and the witness; and in C.

- **The probes failed too.** They come from the kubelet of the node, and their answers no longer got out: the replica stopped being ready after ~25 s, out of the Service, and its container was restarted, once in C and twice in C′.
- **So C′ looked far better than it is:** 211 failed requests of the load, against 721 with the target. The user stopped failing when Kubernetes took the replica out, which is what a gray failure is defined by not having. In C, 5 purchases lost, against 15 to 22.
- **Chaos Mesh called it a success:** `AllInjected`, `AllRecovered`, no warning. The partition did what it was asked.

**What it would cost:** H4c, the difference between C and C′: a fault that Kubernetes sees makes the circuit breaker look useless.

**Signals:** the replica, not the experiment: its `Ready` condition and its restarts during the fault, its `Unhealthy` events (`context deadline exceeded` in the readiness and the liveness).

**Fix (decided):** the target of E2b, the pods that call the catalog, and nothing else. At the end `inject.py` asks the replica since when it is ready: if it is after the fault began, the run is not valid.

## 42. A fault that stays on after its end

**Provoked:** the gray failure of E2b in C′, and in the middle of it, first the agent of the node of the replica deleted, and another time, with the load and the witness, the controller of Chaos Mesh scaled to 0.

- **The agent restarted: nothing.** The partition is a rule in the network of each pod, not something the agent keeps doing. It stayed on while the agent was away, and the new agent took it off on time.
- **The controller gone: the fault didn't end.** The 90 s went by and the rule stayed, with the status still at `AllInjected: True`. The user went on failing (a third of the witness's pages) until the controller was back, 130 s later, and it needed 17 s more: 165 s of fault.
- **Deleting the experiment didn't end it either.** It carries a finalizer, a note that says that the controller has something to do before the object may go: `kubectl delete` waited, and the object stayed with its date of deletion. So would its namespace, and with it the next run. Taking the finalizer out by hand would leave the rule with no object that says so.
- **The rule goes with the pod.** Deleting the replica and its callers, or the namespace, once the controller has let go of it, leaves nothing.
- **An agent that can't do its part can't undo it either** (2026-12-04, with its path to containerd changed to one where nobody is, as it could happen on other machines). The fault didn't go on, and the experiment didn't go away: the controller went on trying to take off what it had never put. `kubectl delete` waited, and the namespace would have waited too.

**Signals:** an experiment older than its duration (`kubectl get networkchaos -A`); `AllRecovered: False`; the rule itself, in the network of the pod, with `1 references` ([how to see it](https://github.com/pgr866/microservices-demo/blob/e6da8edb/chaos/README.md#by-hand)).

**Fix (decided):** `inject.py` waits for `AllRecovered` up to 30 s past the duration, and the run isn't valid without it; it deletes the experiment, and the campaign, before each run, any that was left. The duration stays in the object, so that the fault ends without the script. One that Chaos Mesh can't undo is let go of by force between two runs ([`campaign.py`](../campaign/campaign.py)), only because its pods are deleted right after. Before uninstalling Chaos Mesh, no experiment may be left.

## 43. Synced and healthy, with the shop down

**Provoked:** scenario A as an application that follows git by itself ([`application-a.yaml`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/argocd/lab/application-a.yaml), since deleted), with `selfHeal`, which undoes what is changed by hand, and then three changes by hand with `kubectl`.

- **A field that git says** (`REQUEST_TIMEOUT` of `frontend`): back in 0.7 s.
- **A field that git doesn't mention** (`LOG_LEVEL=debug` in `frontend`): never seen. It was still there after ten syncs, each `Succeeded`, and `kubectl diff` doesn't show it either (fault 31).
- **The catalog scaled to 0.** A doesn't write `replicas`, whose default is 1: the same case. The user got 503 for 68 s, until it was scaled back by hand, with the application `Synced` and `Healthy` all along, also after a forced comparison. In C and D, which write two replicas, it would have been undone.

Why both words were true: `Synced` compares the fields that are in git with those of the cluster, and only those. `Healthy` asks each Deployment whether it has the replicas it wants, and one that wants none has them all.

The opposite happens as well. The scenarios had a Service of type `LoadBalancer`, `frontend-external`, which in kind never gets an address: with the eleven pods ready, the application was `Progressing` for ever.

**Applying in another way?** With `ServerSideApply=true`, in which the API server keeps who wrote each field, the same: a field of someone else's is respected. With `Replace=true`, which writes the whole object, both changes went away, but only at the next sync, and nothing asks for one while the application is `Synced`.

**Signals:** the `generation` of each Deployment, which goes up with every change of its spec, whoever makes it; the available replicas; who wrote each field (`managedFields`).

**Fix (decided):** [`argocd/scenario.py`](../argocd/scenario.py) `check`, before and after each run: every Deployment at generation 1, as it was created, and with at least one replica available. A scenario isn't corrected, but deployed again. The six overlays go without `frontend-external`, and later the base and the shop by hand too: nothing used it.

## 44. A bad commit

**Provoked:** on the same application, commits to a lab branch that go wrong in four ways. A commit took up to 3 min to arrive by itself (183 s for the first), and here Argo CD was told to look at once.

- **It can't be rendered** (a path misspelled): `Unknown`, with the error, and nothing is touched. The user noticed nothing. Nor is anything undone meanwhile: a change by hand stayed until the path was right.
- **An image that doesn't exist:** `Synced`, since the cluster has what git says, and `Progressing`. The new pod never starts, and the old one stays. The user noticed nothing.
- **A file that leaves the list** (`currencyservice.yaml`, in the base): with `prune`, Argo CD deleted the Deployment and the Service, as it should. The user got 503 for 49 s, until the line was back, with the application `Synced` and `Healthy`: what was left was what git said, and worked.
- **A change refused halfway** (the label in the selectors of fault 27): as with `kubectl`, every Deployment refused and every Service taken, and the shop down. The commit that fixed it was pushed 30 s later, and it wasn't applied: Argo CD tries a sync that failed five times, waiting longer each time, with the same commit, and looks at git again only when it gives up. The user got 503 for 322 s. With `refresh` in its retries, each attempt takes the commit there is by then: 34 s.

**Signals:** `Synced` and `Healthy` aren't it. The message of the last sync (`status.operationState.message`), the commit it is working on, and the shop.

**Fix (decided):** `refresh: true` in the retries of every application. The render is checked in the CI before it gets to `main`. And no commit reaches a scenario by itself ([ADR 0008](adr/0008-scenarios-deployed-on-request.md)).

## 45. A tool that is never the same twice

**Provoked:** nothing. Argo CD renders the chart of each tool again with every commit of this repository, whatever it changes, since its values are in it. Two charts come out different each time.

- **Chaos Mesh** makes up its certificates, and a random value for an annotation of its pods. A commit that only added a word to a text had its controller and its two agents restarted. In the middle of a run, that is fault 42: a fault that no one takes off.
- **Grafana** makes up the password of its admin, with a checksum of it in its pod: it would have restarted as well. Seen by rendering its chart twice, and fixed before Argo CD had it.
- **Kyverno** has Jobs to clean up before it is deleted, and for them Argo CD writes two more notes on its own application (finalizers). The application that holds it, where git doesn't have them, took them off, and Argo CD wrote them again: for ever, every few minutes, with both `Synced` and `Healthy`. The run check found it: `Argo CD synced scenarios during the run`.

**Signals:** the age of the pods of a tool after a commit; the syncs in the log of the controller with nothing new in git (`kubectl logs -n argocd argocd-application-controller-0 | grep 'sync operation'`); before all that, the chart rendered twice and compared (`helm template`, with `diff`).

**Fix (decided):** Chaos Mesh's application leaves the certificates and that annotation as they are in the cluster (`ignoreDifferences`, with `RespectIgnoreDifferences` so that they aren't written either): after two more commits of text, the same pods. Grafana goes without an admin, which no one used. The finalizers of Kyverno are in git. Afterwards, not one sync in 7 min.

## 46. A scenario that leaves the list

**Provoked:** scenario C up, with the watch pod, and `c` taken out of the list of the ApplicationSet; then, its application deleted by hand.

- **Out of the list, gone in 30 s:** the ApplicationSet deleted the application, the application what it had deployed, its Namespace among it, and the namespace everything inside, also the watch pod, which was never in git.
- **The application deleted by hand, the same:** 29 s. It carries a note (a finalizer) that has Argo CD delete its objects first. Without the note, it only forgets them, and they go on running.
- **Nothing asks.** It is what a namespace in git means, and what makes `down` a single command. In the middle of a run it would be the end of the run.

**Fix (decided):** the ApplicationSet may write applications, never delete them (`applicationsSync: create-update`): out of the list, C stayed up, and it isn't deleted either if its own file leaves git (`Prune=false`). A scenario is only taken down by `scenario.py`, or with the whole cluster. The other side of it: deleting the ApplicationSet left two of its applications behind, which have to be deleted by name (in AKS, a Job does it: [`nothing-left.yaml`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/terraform/modules/argocd/objects/templates/nothing-left.yaml)).

## 47. A script applied by hand that git puts back

**Provoked:** a line added to `k6/load.js` in the checkout, and `kubectl apply -k k6`, as `k6/run.sh` did at the start of each run.

- **`configured`, and gone in 3 s.** Argo CD keeps the scripts of k6 as git says. A Job started right after reads the ones of the checkout or those of git, depending on which comes first, and nothing in its results says which.

**What it would cost:** a run measured with a load that isn't the one its author wrote.

**Signals:** the script in the cluster against that of the checkout, not the answer of `kubectl`.

**Fix (decided):** `run.sh` applies nothing. It compares each script in the cluster with the checkout, and doesn't start if one differs. A change is tried from its branch, pushed, with Argo CD pointed at it ([`argocd/README.md`](../argocd/README.md#another-revision)).

## 48. A scenario deployed before the mesh

**Provoked:** scenario C deployed by Argo CD with nothing of Istio installed, and then with its CRDs but without `istiod`, which adds the proxy to each new pod.

- **Without the CRDs, refused whole:** Argo CD looks at every object first, and one of a kind that doesn't exist stops the sync before it applies any. With `kubectl apply`, the rest would have gone in.
- **With the CRDs and no `istiod`, `Synced` and `Healthy`:** 21 pods without a proxy, in a namespace labeled for it, with its circuit breaker and its deadline written and read by no one. No event, no warning. An `istiod` that arrives later doesn't change it: the proxy is only added to new pods.
- **It looked better than the real one.** The median page took 10 ms instead of ~30. In the gray failure of E2b the user noticed nothing: without the proxy, `frontend` keeps a single connection, which happened to go to the other replica (fault 14). With the other one, everything would have failed.

**What it would cost:** C measured as a C that doesn't exist, the fastest and most resilient of all.

**Signals:** `1/1` instead of `2/2` in `kubectl get pods`; no target of its proxies in Prometheus.

**Fix (decided):** what the scenarios need goes up in order, each wave once the one before is synced and healthy ([`argocd/scenarios`](../argocd/scenarios)), and `scenario.py up` waits for all of it before it asks for one. Healthy alone didn't do: an application was healthy while its sync was still running, and the next wave went on. And `check` looks for the proxy in every pod.

## 49. An intruder that no one stopped

**Provoked:** the intruder of E3 ([`isolation/e3-intruder.yaml`](../isolation/e3-intruder.yaml)) in scenario A, which has no security at all, with the Service of `redis-cart` pointing at a label that no pod has; before that, by hand, with `redis-cart` at 0 replicas, and with the name of the Service misspelled.

- **`Connection reset by peer`,** the pod with the proxy: word for word what it gets in B, where a NetworkPolicy stops it. It is its own proxy that says it, in both: it accepts the connection, finds no way to Redis, and cuts it. Only the time differs, 0.01 s here and 1.01 s in B.
- **`Connection refused`,** the pod without the proxy, in 0.01 s; in B, no answer at all.
- **The opposite too:** in B, `nc -z redis-cart 6379` from the pod with the proxy says that the port is open, for the same reason. A scan of ports would have found the security factor useless.
- **A name that doesn't exist** doesn't get in either (`Name does not resolve`), and neither does a pod that never started.

**What it would cost:** H2, confirmed by a typo. A run in which Redis was down for a moment would count as one more intruder stopped, in any scenario.

**Signals:** none in the intruder. Those of the two ends: the packets that Cilium dropped in those seconds, and whether someone who may get in does.

**Fix (decided):** [`isolation/e3.py`](../isolation/e3.py) asks for a secret that it has just put in Redis, and nothing but saying it is getting in. Before and after each attempt, a control, the same pod with the identity of `cartservice`, has to get it. And each "no" needs packets dropped by a NetworkPolicy on the nodes of the two ends. Here neither was so: the control didn't get in, and nobody had stopped the others. The run isn't valid.

## 50. A noisy neighbor that bothers no one

**Provoked:** the neighbor of E3 ([`isolation/e3-neighbor.yaml`](../isolation/e3-neighbor.yaml)) in scenario A with a single thread instead of one per CPU, with the load and the witness.

- **The user noticed nothing:** the slowest pages went from 38 to 40 ms, 1.05 times. With a thread per CPU, in the same scenario, 6.3 times.
- **It did what it was asked:** it used all of its CPU, 1.00, and reserved its 200m. But the node has 8, and there were always others free. CPU is only shared out when there isn't enough for everyone; until then, what each pod reserves, and the limits, don't matter.
- **The number of threads depends on the node:** 8 of them, right here, would be four for each CPU of a node of AKS. `--cpu 0` takes one per CPU, whatever the node.

**What it would cost:** H3 the other way round. A protecting the user as well as B, and the limits for nothing.

**Signals:** the CPU that the neighbor used against that of its node; how long the pods next to it waited for theirs.

**Fix (decided):** part of the validity of a run is what it did, which stress-ng itself says at its end: the CPU that it used, at least 90 % of its limit or, without one, a quarter of the node. Asking for half of it, as at first, was tried on the wrong neighbor: one that had it all to itself but for the desktop, where a video was on, got 3.66 of 8 and wasn't valid; and in AKS the shop itself will need most of each node. And its file says what it reserves, or the `LimitRange` of B and D would give it some, and A and C none.

## 51. A noisy neighbor that isn't let in

**Provoked:** the neighbor of E3 reserving 500m, in B; and reserving 4 CPU in A, as in fault 8.

- **B doesn't let it in:** `must be less than or equal to cpu limit of 200m`. The `LimitRange` gives a container with no limit the default one, 200m, and then it reserves more than it may use. It isn't the maximum of the namespace (1 CPU), nor the quota: it is the default.
- **A does:** nothing there looks at what a pod reserves. With 1 CPU the slowest pages took 2.7 s, and with 4, one page in five failed.
- **A Deployment would have been refused by someone else,** Kyverno, which wants the limits written in its template before the `LimitRange` puts any (fault 29). Only a bare pod gets them.

**What it would cost:** the best result of all, and a false one. With no neighbor in B, its user notices nothing, and A's suffers: H3 confirmed, by an admission that refuses and not by a limit that limits. Both are part of the security, but only one is what H3 is about.

**Signals:** the answer to the creation of the pod, for whoever looks at it; no pod, no CPU used, no series of it in Prometheus.

**Fix (decided):** the neighbor reserves 200m, the most that B and D let in without a word about limits (ADR 0009). If it isn't let in, the run isn't valid, with the reason of the admission. The limit it got is in `fault.json`.

## 52. A noisy neighbor outside the cluster

**Provoked:** nothing, the first two times: a video in the browser of the machine that runs kind, during a run of the neighbor in C; and the machine short of memory, with 1.5 GiB in swap, during another in A. Then, looking for a neighbor that slowed down what measures it, the neighbor of E3 on the node of k6, in A.

- **The video took ~2 of the 8 CPUs.** In C the slowest pages were at 63 ms before the neighbor started, and not at 38, and while it was on they went to 742: 11.8 times, against 4.3 and 3.9 with the desktop quiet. C would have come out worse than A. No page failed, no pod restarted, and the scenario was what git says. That run was thrown away for another reason: the neighbor only got 3.66 CPU, less than what it was then asked for.
- **Out of memory, everything stopped for ~10 s:** the probes of pods on every node, Kyverno and the API server itself failed at once, and the witness lost 18 pages in a minute in which a neighbor of a single thread was on, which bothers no one.
- **k6 itself, hardly.** With the neighbor on its node, k6 waited for a CPU 2 to 3 % of the time, against 0.1 to 0.2 without it. The requests took as long seen from its proxy as from that of `frontend`, 92 and 91 ms: what was slower was the shop. k6 reserves 1 CPU for the load and 0.25 for the witness, and a pod that reserves its CPU gets it.

**What it would cost:** a number of the machine, put down to the scenario that was on at that moment.

**Signals:** the slowest pages before the neighbor, against those of other runs of the same scenario; the CPU of the machine that isn't of any pod (`node_cpu_seconds_total` less that of the containers: 0.5 to 1 in a quiet run, 2 to 3.7 in that one); `free -m`; the failed probes of pods that have nothing to do with each other (`kubectl get events -A`).

**Fix (decided):** in kind, nothing else on the machine while it measures, the memory looked at before (the API server restarted if it has grown, [`kind/README.md`](../kind/README.md#before-measuring)), and each run twice. In AKS each node is a machine of its own, and no one else is on it.

## 53. A load that goes on without its run

**Provoked:** a batch of short runs ([`campaign/lab/short.toml`](../campaign/lab/short.toml)) cut in the middle of one, twice: with a SIGTERM, what Ctrl+C or a cancelled pipeline send, and with a SIGKILL of the batch and everything below it, which is what a power cut or a killed runner are for the cluster.

- **With the SIGTERM,** the load and the fault stopped with it. The run stayed in its directory as `cut`.
- **With the SIGKILL,** the two Jobs of k6 went on by themselves. They are objects of the cluster, and don't know who created them. The scenario was what git says, in every check: nobody had touched it.
- **The next run** would have had two loads, its own and what was left of the other.

**What it would cost:** a shop that looks slower, or a CPU limit that is reached when it wouldn't be, in the run that came after each cut. Nothing would fail.

**Signals:** Jobs in the namespace `k6` with no one waiting for them; twice the requests that k6 says it sent in the proxy of `frontend`.

**Fix (decided):** [`k6/run.sh`](../k6/run.sh) refuses to start next to another run, and says which one. [`campaign.py`](../campaign/campaign.py) deletes, before each run, the Jobs, the experiments and the scenarios that are left. And a run without its `done.json` is `cut`, whoever cut it: it counts as one of its three attempts, so that cutting a run that looks bad isn't a way to have it again for free (ADR 0011).

## 54. A run that nobody misses, and one that is another's

**Provoked:** with the batch finished, the directory of a run deleted; the files of the run of A copied into that of C; and a directory that isn't in the plan.

- **Looking at what there is, nothing is wrong.** The files that are left are good, and any script that goes through them gives its averages with one run less. With few rounds, one scenario has a run less than the others and no number says so.
- **The files of A in the place of C** are those of a good run, with another name.

**What it would cost:** a comparison between five runs and four, or between A and A.

**Signals:** none in the data. Only against a list of what there had to be.

**Fix (decided):** the index ([`results.py`](../campaign/results.py)) isn't a log of what was done, but what there is against the plan. The deleted run has its row, `missing`, and the command exits with 1. The files of A in the place of C were noticed too, until 27 December 2026: each run had to say of itself what its directory says. Nobody but whoever provoked it had ever mixed them, and that check went ([ADR 0036](adr/0036-the-campaign-in-two-scripts.md)).

## 55. A good run repeated because of whoever reads it

**Provoked:** not on purpose, twice, in the first short batch.

- **The script that read the number failed:** it looked for 2 min of witness before the fault, and the short plan had 1. The run was good. The batch took the error for a run that didn't count, and measured it again.
- **A rule was applied where it made no sense:** that Prometheus has readings of nine tenths of the run. The intruder goes without a load, for half a minute, and has none. Two good runs were repeated.

**What it would cost:** three tries of a number, of which only the last is kept. If what fails is the reader, and it fails more with some numbers than with others, the batch repeats until it likes what it sees, and nobody has cheated.

**Signals:** several attempts of the same run, with the same reason; files that are complete in an attempt that doesn't count.

**Fix (decided):** whether a run counts and what its number is are two questions, in that order, and the second one can't change the first. A number that can't be read leaves the run valid, with a note in the index, and the command exits with 1: it is the script that is put right, and the number is read again from the same files. Written in ADR 0011 as one more thing that isn't a reason to repeat.

## 56. An image that isn't on every node

**Provoked:** the image of a service removed from one of the two nodes of the shop (`crictl rmi`), with the cluster at rest.

- **The cluster has nothing to say.** An image that no pod uses isn't missed by anyone, and the node is `Ready`.
- **The pod that lands there,** which the scheduler decides anew with each deployment, downloads the image then. When it was provoked, kind ran images built on this computer, in no registry, and the pod didn't start.

**What it would cost:** in AKS, the download of an image inside the time that a pod takes to be ready. The recovery of E2 would be that of the registry, in some runs and not in others.

**Signals:** `Pulling` in the events of a pod, for whoever looks.

**Fix (decided):** before the first run, the batch puts a DaemonSet in each pool whose pod mounts every image that its pods may need as a volume. The kubelet has to have them, or fetch them, before it starts, and nothing of them is run, so it works with images that don't even have a shell. If one doesn't get there in 10 min, the campaign stops and says why.

## 57. A service that stops after its ten thousandth call

**Provoked:** not on purpose: it was in every run of the pilot in B and D. Afterwards, `currencyservice` alone in a container, with the limit it has in B, and 110 calls a second.

- **In B, for 2 to 4 s, 26 to 30 s into the measurement,** several pages in a row took more than 100 ms, and some half a second. In the six runs with a witness, at the same moment. **In D, at 110 to 114 s,** also in the six. In A and C, never.
- **It is the number of calls, not the time.** D has two replicas, and each one gets half of them: from the beginning of the load, 88 s in B and 172 s in D.
- **The engine of Node.js compiles what runs a lot,** and for that it counts calls. Everything that a request to this service goes through has been called the same number of times, so it all gets there at once. It is work of another thread, next to the service, but the CPU limit is of the container: the compiler used up the 20 ms of each 100, and the service didn't run.
- **Alone, after ~10,400 calls, it stopped for 1 s** in which 220 calls took more than 60 ms. The more CPU it may use, the less it is noticed: with 300m, the slowest of all took 203 ms; with 500m, 90; with 1 CPU, or no limit, none over 60. It isn't the garbage collector, which worked all along for 3 ms every 12 s.

**What it would cost:** the cost of the security, made of a moment that happens once. In E1 it fell in the step that is compared, in B, and in the next one in D. In E3, within the 2 min before the neighbor, in B: the pages were slower before it than while it was on, and the neighbor seemed to make the shop faster (0.85 times, in both rounds).

**Signals:** slow pages all together, at the same moment of every run of a scenario; none in the scenarios without limits. The share of periods stopped by the limit, as an average, hardly shows it (2 %).

**Fix (decided):** the warm-up is 3 min instead of 1, and that of E1 goes at the rate of its last step, so that it is over before anything is measured (ADR 0013). In the six runs that checked it, the stop was over before the measurement, and the neighbor in B gave 0.97 instead of 0.85. That doesn't take the limit out of the results: the limits of the campaign are still to be sized (Task 8), and this service needs more room than its average says.

## 58. A limit taken for the cost of the security

**Provoked:** E1 in A and B up to 60 page loads a second, with the limits that B has today, and again in B with that of `frontend` at 1 CPU instead of 200m, and nothing else changed.

- **At 20 a second, B is like A:** 39.9 and 38.0 ms the slowest pages. At 60, 233 and 45.
- **It grows from 30 on,** which is where `frontend` begins to be stopped by its limit: 7 % of the periods at 30, 71 % at 40, all of them at 50.
- **With that limit at 1 CPU, at 60, 57 ms.** NetworkPolicies, mTLS `STRICT`, identities and admission were the same.
- **The witness counts too.** In the rest of the experiments it loads 8 pages a second more, and its purchases are dearer than the average page. There, at 28 a second, `frontend` was stopped in 18 to 26 % of the periods in B, and the slowest pages of the witness took 64 ms instead of the 45 of A.

**What it would cost:** H1 rejected because of a number that someone wrote in a file months before.

**Signals:** a difference that grows with the rate; the share of periods stopped by the limit ([ADR 0003](adr/0003-metric-throttled-periods.md)), next to each result.

**Fix (decided):** E1 is compared at the rate of the campaign and not at the highest one, and no container of B and D may be stopped by its limit in more than 5 % of its periods, neither at the last step of E1 (ADR 0012) nor with the witness (ADR 0013). Sizing them is for Task 8, with the rate of AKS.

## 59. A counter read from two places

**Seen in AKS, in the first session; its guard provoked in kind.** The API server of AKS is two copies behind one address, each with its own counters, and Prometheus reads whichever answers. In kind, which has one, it was started again twice, 92 s apart, as `campaign.py` does when it is short of memory, and a pod was created afterwards.

- **In AKS:** the counter of the pods created went back 27 times in half an hour. `rate()` takes each time for a restart of the counter, and the mean time to create a pod would have come out as a number, with no error, made of the counters of two machines.
- **In kind, the start of the API server changed twice; its counter went back only once.** No pod was created between the two restarts, and a counter that nobody has used yet isn't there to go back. The question `counters`, which looked at the counter, said yes while the rule had been made silent by the other.
- **With the guard:** for the pod created after the restarts, the mean without it was 5.9 ms; the rule said nothing.

**What it would cost:** H4b in AKS with a time of the admission that means nothing.

**Signals:** `resets()` of a counter that only grows, where nobody restarted anything; `process_start_time_seconds` of the API server that changes from one reading to the next.

**Fix (decided, [ADR 0022](adr/0022-the-time-of-the-admission.md)):** the time of the admission comes from Kyverno and istiod, one target for each of their pods. The two rules of the API server say nothing where the one that answers has started at another time more than once in half an hour, and the question `counters` ([`azure/check.py`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/azure/check.py)) asks that same thing: in kind it now said no, only written down, with the rules silent, as they should be.

## 60. What a pod reserves isn't the sum of its containers

**Seen in AKS, in the first session; provoked in kind.** The question `reserved` added up the requests of the containers of each pod of Microsoft.

- **In AKS it said that Cilium reserves nothing,** where the list of the CI says 100m. Cilium asks for its CPU in a container of start, which runs before the others and ends; the scheduler counts it, and `kubectl describe node` said 240m of Microsoft on each machine, the same as the list. The room next to D, which the question measured as 240 and 330m, was 140 and 230: what the CI had said.
- **In kind:** a bare pod whose container asks for 10m and whose container of start asks for 9 CPUs, on nodes of 8. It stayed `Pending`, «1 Insufficient cpu». The sum of its containers: 10m; what the scheduler counts: 9,000m.

**What it would cost:** a list of what Azure puts in each machine «put right» from that «no», and the CI promising 100m per machine that aren't there.

**Signals:** `kubectl describe node`, which counts as the scheduler does, against the sum of the requests of the containers.

**Fix:** the question counts as the scheduler does: the containers and the sidecars (containers of start that go on running) together, or the biggest container of start with the sidecars started before it, whichever is more ([`azure/check.py`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/azure/check.py), `requested`). The CI counts with the same function. Its AKS that isn't there asks for Cilium's CPU in a container of start, with a list that says it reserves nothing: with the old count the question said yes to that list, and now it says no.

## 61. A signature asked of only some images

**Provoked in kind, in a namespace with the mesh and the security factor,** with the policy that asks for the signature of the CD (then a lab, now [`kustomize/policies/verify-images.yaml`](../kustomize/policies/verify-images.yaml)) believing the workflow of another project, [podinfo](https://github.com/stefanprodan/podinfo), whose images are signed from GitHub as ours will be. A pod with its image, signed; Istio adds the proxy, from Docker Hub, with no signature of that project.

- **Asked of every image, as the policy has it: refused,** naming the proxy twice. Istio adds it among the containers of start (the sidecar, and its check of the network), not among the containers.
- **The same, with the check looking only at the containers,** as the examples of Kyverno's documentation do: refused too. Kyverno refuses by itself any image that the policy asks for and that no check verified.
- **Asked only of the images of one registry,** as those examples do (`ghcr.io/…/*`): **admitted,** with the check looking at the containers, and also with it looking at all of them. The proxy wasn't asked for anything, and got in unsigned and without a word.

**What it would cost:** in B and D, a container that nobody scanned in every pod, the proxy, while the policy is in place and the CI is green. Also the Redis of the shop and the images of E3, which come from Docker Hub too.

**Signals:** none in the pod, nor in Kyverno: it was admitted. Only reading the policy, or the images of a pod that is running against what the CD signed.

**Fix (decided, [ADR 0023](adr/0023-what-a-signature-says.md)):** the policy asks for the signature of every image (`matchImageReferences: glob: "*"`) and its check looks at the containers and at those of start; Kyverno refuses by itself any other that no check verified. The CI fails with a policy that only warns, or lets in when Kyverno doesn't answer ([`ci/check.sh`](../ci/check.sh)). The images of others that run in B and D are copied and signed by the CD; one that is left out doesn't get in.

## 62. A slow «yes» that becomes a «no»

**Provoked in kind,** with the same policy and Kyverno just started, so that it remembered nothing: a pod with two images that it had never seen, both signed (two releases of podinfo).

- **With 10 s to answer,** what the webhooks of Kyverno have by default: refused at 10.1 s, «context deadline exceeded». The API server gave up waiting, and with `Fail` that is a «no».
- **With 30 s:** admitted at 9.4 s.
- **Each image that Kyverno hasn't seen** cost 4.3 to 4.9 s, and the first one after it starts 6.5 s: it goes to the registry for the signature and to Sigstore for its keys, over the internet. Once it has checked one, ~2 ms.

**What it would cost:** in B and D, a pod refused for being slow, which its ReplicaSet tries again later. A scenario deployed whole, or a pod-kill that reaches a copy of Kyverno that hadn't seen the image, would wait for a retry that has nothing to do with the security, and the recovery would be longer for it (H4b).

**Signals:** `FailedCreate` with «failed calling webhook … context deadline exceeded», and a time of exactly 10 s in the API server for the webhook of the policy.

**Fix:** 30 s, the most that the API server allows. What the signature costs a new pod in B and D, in kind and with three copies of Kyverno in AKS, is measured in the next branch, with the images of the registry in the scenarios.

## 63. A package that refuses the copy that creates it

**Seen in GitHub, on the first run of the CD.** The job pushed the ten images of the shop with `docker push`, each one to a package that didn't exist yet, and GitHub created the ten. Then it copied Redis from Docker Hub to a package of its own, with another tool (crane), and the same login.

- **GitHub let the copy start, and created the package:** it was there afterwards, public and linked to the repository, and empty.
- **And it refused one of its writes:** «DENIED: permission_denied: write_package». The run stopped there, as it has to: nothing was signed, and the ten images of the shop stayed in the registry, unsigned.
- **Not a missing login:** with none, and with a false one, GitHub refuses before, when the tool asks for its pass (tried from this computer).

**What it would cost:** a CD that stops at each image of others that appears for the first time, when one is updated or a new one is added to B and D.

**Signals:** the error on a write, not on the pass; the package listed on the page of the owner, with no version in it.

**Fix:** the images of others are copied with Docker (`docker buildx imagetools`), the same way in as the push that worked, which keeps the digest; and each copy is tried up to three times, since what was uploaded stays. The second run copied the four at the first try, in packages that already existed: a package born in the middle of a copy has to be seen again the day that a new one appears.

**And the push too.** On 17 December 2026 a run stopped pushing one of the ten images of the shop, into a package that existed: «unknown blob», a refusal of the registry in passing. Nothing was signed, and the same job, started again, went green. The push is tried up to three times since then, as the copies.

## 64. An entrance ill until production is up

**Seen in kind, putting up the first session with the public entrance** ([`entrance/`](../entrance/README.md)), which sends to the `frontend` of the scenario that plays production. The scenarios are deployed when a run asks for them ([ADR 0008](adr/0008-scenarios-deployed-on-request.md)), so at the start of a session none is.

- **Its route was accepted by its Gateway,** and «not resolved»: the Service where it sends wasn't there (nor the namespace that lets it in).
- **Argo CD gave the entrance as ill** (`Degraded`): the check of health that it brings for a route also asks that.
- **And the session never ended:** the application that holds them all waits for each one to be healthy, wave after wave, and [`session.sh`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/argocd/session.sh), since deleted, for that one. Without a word of error: «waiting for healthy state».

**What it would cost:** no session, until somebody deployed the scenario of production by hand, which the session itself is needed for.

**Signals:** the application of the entrance `Degraded` with «Caused by HTTPRoute»; the route with `ResolvedRefs=False` and «RefNotPermitted».

**Fix:** a check of health of our own for the routes (`values/argocd-values.yaml`): healthy once its Gateway accepts it, and ill if it refuses it. Whether production is up is the business of production. Since 28 December 2026 production and the entrance come together ([ADR 0040](adr/0040-production-is-a-scenario-of-its-own.md)): it is ill for some seconds, nothing waits for it, and that check is gone.

## 65. A session that goes on reading the branch before

**Seen in kind, moving an open session from the branch of the work to a lab branch at the same commit,** to try the production that follows git ([`session.sh`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/argocd/session.sh), since deleted, `start <the lab branch> c`, over the session that was there).

- **The application that holds the session took the new branch,** and said `Synced` and `Healthy`.
- **What it holds didn't:** the ApplicationSet, istiod and the scenario of production went on reading the branch before, 40 s and a minute later, without a word. A commit pushed to the new branch would have reached nobody.

**Why:** Argo CD keeps what it renders by commit, and the branch, which is written inside what it renders, isn't part of the key: the same commit by another name gives it what it already had.

**What it would cost:** a session that tries a branch and deploys another, which says that it is synced; and a production that doesn't follow the branch that it was given.

**Signals:** the field `targetRevision` of the ApplicationSet and of each application, different from that of the application that holds them, with everything `Synced`.

**Fix:** `start` asks Argo CD to render it again from git (a hard refresh, `argocd.argoproj.io/refresh=hard`), and waits until the ApplicationSet reads the branch that it was given. A new session, or a new commit, never had it: what changes is the name, not the commit.

## 66. A hook that fails says only its name

**Seen on the kind of [`terraform/kind`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/terraform/kind/cluster.yaml), destroying Argo CD with an application that nothing lets go** (a finalizer of nobody, `example.org/nobody-removes-this`), with the Job that deletes what is left limited to 90 s instead of 10 min.

- **Terraform stopped at the projects of Argo CD,** and said only: `job nothing-left failed: BackoffLimitExceeded`. Neither which application, nor why.
- **The reason was in the cluster,** in the log of the Job: `timed out waiting for the condition on applications/stuck`, and in the application itself, being deleted and held by its finalizer.

**Why:** Helm waits for a hook as for any Job, and when it fails passes on only its state. What the container said stays in its pod, which the hook keeps when it fails (`hook-succeeded` deletes it only when it ends well).

**What it would cost:** a destroy that fails in a job of GitHub, whose author can't look inside the cluster: the next step would be to guess, with the machines on.

**Signals:** `BackoffLimitExceeded` from Helm on the release `argocd-projects`; the pod `nothing-left-…` in `argocd`, ended with an error; an application with `deletionTimestamp` and a finalizer.

**Fix:** when Argo CD doesn't go, [`azure/infra.py`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/azure/infra.py) asks the cluster itself, with its pass: which applications are still there, which are being deleted and held by what, and the last lines of the Job. And it goes on to the cluster, which takes Argo CD with it. Repeated once the application let go, the destroy went on from where it was, and ended in 10 s. **Since 27 December 2026 there is no such Job:** Argo CD goes with its cluster ([ADR 0039](adr/0039-azure-with-terraform-and-a-few-commands.md)).

## 67. An interval that covers less than it says

**Seen comparing the analysis with R** ([`analysis/reference/`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/analysis/README.md#r-as-the-referee)), on two runs against two, the size of the [pilot](notes/pilot.md): the seconds until the user is served again, 3.3 and 4.0 in one scenario, 3.8 and 4.1 in the other.

- **The first version of the analysis** gave the shift, −0.3 s, with a 95 % interval from −0.8 to 0.2: the smallest and the largest of the four differences.
- **R 4.6** gave the same shift, and an interval from −∞ to ∞, which covers 100 %.

**Why:** an exact interval is made of the differences between the runs of the two scenarios, leaving out as many at each end as chance allows. With two against two, the smallest and the largest difference already cover only 4 times in 6, 67 %: no interval short of every number reaches 95 %. R did the same as the first version until 4.6, which says so instead. The interval that wasn't was written as if it were.

**What it would cost:** a report of the pilot, or of a campaign with a run missing, with intervals that look as narrow as the data and claim a certainty that two values can't give. Nothing fails: the numbers are right, and only the claim isn't.

**Signals:** R and the analysis disagree only on the ends of the interval, never on the shift nor on p; the interval is exactly the smallest and largest difference.

**Fix:** the interval of R 4.6, and next to it, always, how much it really covers. With two against two the report says that there is no interval, and H4b that it can't bound. Since 27 December 2026 the analysis doesn't give that interval, but the median of each scenario and from its lowest to its highest value, which claim nothing more than what was seen ([ADR 0037](adr/0037-the-analysis-with-scipy.md)).

## 68. An empty list taken for none

**Seen repeating the short plan in kind,** with the options that the pipeline of the experiment gives `campaign.py` (`--round next --for 1h`): deploying B for the first run, the campaign broke, with a traceback that ended in `argocd/scenario.py` while it waited for B to be ready: `TypeError: 'NoneType' object is not subscriptable`.

- **`kubectl get pods --ignore-not-found -o json` prints nothing at all when there are no pods,** not an empty list. `scenario.py` read that nothing as «not there», and then asked it for its items.
- **Only for a moment:** Argo CD had created the Deployments, and their ReplicaSets hadn't created the pods yet. In the 47 deployments of the pilot and the short plans since, it never fell in it.
- **And it said the wrong thing.** Python ends with 1 when it breaks, and 1 is what `campaign.py` says when a round ended with runs missing. A job of the pipeline would have gone on to the next round, as if this one had ended; B stayed up, `Synced` and `Healthy`, with nobody measuring it.

**Why:** `--ignore-not-found` is for an object that may not be there. For a list, «nothing found» is an empty list, and the flag makes kubectl drop it. And one exit code had two meanings.

**What it would cost:** in AKS, a round whose runs weren't measured taken for one that was, and the next round begun; the index would say «missing» hours later, and the runs would be measured out of their place in the order.

**Signals:** a traceback in the log of the campaign that ends in `scenario.py`; exit code 1 with no line `N runs, M missing`; a scenario up with no run going on.

**Fix:** a list is read without `--ignore-not-found` (`every`, in `scenario.py`), and `campaign.py` ended with 2 when it broke. Since 27 December 2026 it needs no codes: 0 if every run is there and valid, and anything else puts the job of the round in red, for the author to look at before approving the next one ([ADR 0036](adr/0036-the-campaign-in-two-scripts.md)). The scenario left up, the next attempt took down, as it always does. Repeated, the short plan ended with every run valid at the first try.

## 69. A command that isn't there passes nothing on

**Seen in the first rehearsal of the pipeline of the experiment,** with kind inside a machine of GitHub and the scripts in the image of [`campaign/Dockerfile`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/campaign/Dockerfile). Kind, Argo CD, the tools and the session came up in 10 min; then each run ended in 2 min, not valid, with the same last line: `error: no objects passed to create`. After four in a row the campaign stopped, as it has to ([ADR 0011](adr/0011-order-and-repetition-of-the-runs.md)), the round said no, and the job ended red with what it had measured kept.

- **`k6/run.sh` writes the Jobs of k6 with `envsubst`, and hands them to `kubectl create` through a pipe.** On the computer of the author, `envsubst` comes with the system. In the image, Alpine with what was asked for and nothing else, it wasn't there.
- **The pipe went on with nothing:** `kubectl` got an empty input and said that, and its line was the one that the index kept. The `command not found` was further up, in the log of the run.

**Why:** what a desktop has without anybody asking for it is a dependency too, and nothing wrote it down. The CI doesn't run the scripts of the experiment against a cluster; only the rehearsal does.

**What it would cost:** in AKS, a round of four failed runs and a job stopped, the cluster on and the author waiting; a run per tool, for each tool that the desktop has and the image doesn't.

**Signals:** every run of every scenario not valid in the same way, in a couple of minutes; a last line of `kubectl` about its input, not about the cluster; `command not found` in `output.txt`.

**Fix:** `envsubst` in the image, and the image checks, when it is built, every command that the scripts run, and that `date` gives milliseconds: without one it isn't built, and says which. Tried taking `envsubst` out: «envsubst is missing». Since 27 December 2026 there is no such image: the job runs in the machine of GitHub, an Ubuntu, and installs `envsubst`.

## 70. An autoscaler with nothing to read

**Provoked in kind,** in D with the autoscaler of the demo ([the note](notes/autoscaling.md)) reading 1 % of the CPU of `frontend`, with Argo CD told to leave metrics-server alone for a while. Two ways.

- **metrics-server at 0 pods.** 15 s later the autoscaler said `<unknown>` instead of its share, and its status «the server is currently unable to handle the request». It stopped acting: whatever the load, `frontend` would stay at its pods. Nothing else in the cluster complained.
- **metrics-server without `--kubelet-insecure-tls`.** The kubelets of kind serve their port with a certificate that nothing in the cluster signed, and that names no address: «x509: cannot validate certificate … because it doesn't contain any IP SANs». It read no node, and never got ready. On a new cluster that is the same as the first way; here the change was a rollout, and the old pod went on serving until the new one was ready, which it never was.
- **And a namespace that doesn't finish.** With metrics-server down, a namespace with a ConfigMap was deleted: the ConfigMap went at once, and the namespace stayed `Terminating` for as long as it was down, almost 4 min, with the condition `NamespaceDeletionDiscoveryFailure` on `metrics.k8s.io/v1beta1`. It ended 46 s after metrics-server was asked back.

**Why:** the autoscaler doesn't measure anything itself; it asks the API server, which passes the question to metrics-server, an API added from outside (`APIService`). When that API doesn't answer, the autoscaler has no number, and waits. And to empty a namespace the API server asks every API it serves what it holds there: if one doesn't answer, it can't be sure that nothing is left, and keeps the namespace.

**What it would cost:** a demo, or a cluster of production, where the pods never go up with the load, and only the status of the autoscaler says why. In the experiment, a scenario that isn't deleted between two runs: `argocd/scenario.py down` waits 4 min and stops the campaign. AKS brings its own metrics-server, and its namespaces depend on it the same way.

**Signals:** `<unknown>` in `kubectl get hpa`; `ScalingActive False` with `FailedGetContainerResourceMetric`; `kubectl get apiservice v1beta1.metrics.k8s.io` False, `MissingEndpoints`; a namespace `Terminating` with nothing in it.

**Fix:** metrics-server at rest in kind, by Argo CD, which brings it back in seconds if it goes, and with `--kubelet-insecure-tls` ([`values/kind/metrics-server-values.yaml`](../values/kind/metrics-server-values.yaml)). `kubectl get hpa` says at once whether it reads.

## 71. An autoscaler that reads the proxy, or nothing

**Provoked in kind,** with the autoscaler that `kubectl autoscale` writes, which reads the CPU of the whole pod, as a share of what the whole pod reserves.

- **In D, it followed the proxy.** Each pod of `frontend` has the app, which reserves 100m, and the proxy of Istio, which reserves 20m. At 20 page loads a second, the app of each pod used ~45m, 45 % of its reservation, and its proxy ~90m. The whole pod: 135m of 120m, 112 %. With a target of 80 %, the autoscaler added a third pod at the rate of the pilot, where the app alone said that two were enough.
- **In A, it read nothing.** The app reserves nothing in A and C, and a share of nothing can't be computed: «missing request for cpu in container server», both with the CPU of the whole pod and with that of the app, so neither ever acted. Its minimum, though, it applied at once: A went from 1 pod to 2 without a reading.
- **Two autoscalers on the same pods** both stopped, «AmbiguousSelector».

**Why:** a share is what is used over what is reserved. The proxy reserves little on purpose, so that 21 of them fit in the machines of AKS (Task 4), and uses as much CPU as the app or more: with it in the sum, the share is mostly the proxy's. Without anything reserved, there is no share.

**What it would cost:** an autoscaler that adds pods for its proxies, earlier than the app needs, or one that never acts and says so only in its status; in a demo, a number that says something else.

**Signals:** in `kubectl top pods --containers`, the proxy using more than the app; `kubectl describe hpa`, «missing request for cpu in container …»; `AmbiguousSelector` with two.

**Fix:** the autoscaler of the demo reads only the container of the app (`ContainerResource`, `server`), in D, where it reserves 100m. Where the app reserves nothing, a target in millicores instead of a share works: `--cpu=200m` in A read 3m per pod at once.

## 72. Argo CD and the autoscaler fight over the pods

**Provoked in kind,** with D as production (since 28 December 2026 it is a scenario of its own), which follows git by itself and puts back what is changed by hand, and an autoscaler with a minimum of 3 pods of `frontend`, where git says 2: what an autoscaler does with load, without load.

- **Every 15 s,** the autoscaler set 3 pods, and Argo CD, 2 to 5 s later, 2 again: 12 changes of the Deployment and some 16 pods created and killed in the first 2 minutes, each one with its 5 s of pause before stopping.
- **Then Argo CD waited longer each time:** after the first minute it put them back once more a minute later, then two and a half minutes after that, and not again in the four that followed; the pauses go on growing, up to minutes, but it doesn't give up. The application went from `OutOfSync` to `Synced` and back, never still.

**Why:** both are controllers that write the same field, `replicas`, each to what it is told: git says 2, the autoscaler says 3. Argo CD puts back what differs from git, and its pauses grow after each try so as not to loop.

**What it would cost:** with load, a production that loses pods while it needs them, every few minutes, and an application that is never `Synced`. In the experiment, nothing: no scenario that is measured has an autoscaler nor follows git.

**Signals:** the `generation` of the Deployment going up by itself; `SuccessfulRescale` of the autoscaler and syncs of Argo CD alternating; pods created and deleted with nothing failing.

**Fix:** who writes each field. [`application-autoscaled.yaml`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/argocd/lab/application-autoscaled.yaml), since deleted, is D with the autoscaler in git, and tells Argo CD not to compare the pods of `frontend` (`ignoreDifferences`) nor to write them when it syncs (`RespectIgnoreDifferences`). With 80 page loads a second for 4 min, the autoscaler took `frontend` from 2 to 5 pods and Argo CD stayed `Synced` all along, without touching one. Production, which has one since 28 December 2026, does it in a simpler way: git doesn't say how many pods `frontend` has ([`kustomization.yaml`](../kustomize/overlays/production/kustomization.yaml)), and with nothing to compare there is no fight.

## 73. A webhook that Azure and Argo CD both write, and the policies that never arrive

**Not provoked: found in AKS** on 29 December 2026, in the second session. `infra.yaml` had ended in green, and 10 minutes later the tools weren't ready.

- **Azure adds two conditions to the webhook of cert-manager,** `control-plane` and `kubernetes.azure.com/managedby`, so that it doesn't look at the namespaces of AKS. It does so with every webhook without the annotation `admissions.enforcer/disabled`, which those of Kyverno and the injector of Istio have. Of the others, Argo CD only saw a difference in this one.
- **Argo CD saw a difference with git and synced again,** each time with success, and each time Azure put them back: `cert-manager` was `OutOfSync` and `Healthy` for good.
- **And the rest was waiting for it.** `tools` brings the applications in order, and doesn't go on to the next ones until those before are fine. Kyverno was there, but `kyverno-policies` hadn't been created: B and D would have been deployed without a single policy looking at their pods.

**Why only there:** kind has nobody that writes in the webhooks. And not in the first session, because cert-manager came the day after it, with the public entrance.

**What it would cost:** a campaign that doesn't start, because `scenario.py` asks for every tool `Synced` before it deploys. Without that check, H1 and H4b measured without Kyverno, and nothing in red.

**Signals:** an application `OutOfSync` and `Healthy` whose last sync succeeded a moment ago; `tools` in `Progressing`, «waiting for healthy state of argoproj.io/Application/cert-manager»; fewer applications than in kind.

**Fix:** [`cert-manager.yaml`](../argocd/tools/templates/cert-manager.yaml) tells Argo CD not to compare those two conditions (`ignoreDifferences`), and only those. `tools` didn't take the correction by itself: its sync was still waiting at the old commit, and it had to be stopped first (`argocd app terminate-op tools`, or its `operationState` to `Terminating`).

## 74. An image signed too many times

**Not provoked: found in AKS** on 29 December 2026, and then measured, with pods that are asked for and never created (`--dry-run=server`), right after starting the three copies of Kyverno again.

| Image | What it has next to it | How long its pod took to be admitted |
|---|---|---|
| `frontend`, `checkoutservice` | 2: a signature and the list of what it carries | ~6 s |
| `redis` | 6 | ~8 s |
| `proxyv2`, `k6` | 30 | 30 s: refused the first one, admitted the second |

- **B took 128 s to be ready,** where A took 63: nine of its eleven services were refused at least once, and asked again.
- **The noisy neighbor never got into D,** and that run wasn't valid.
- `cosign verify`, from this computer: 5 s for `frontend`, 32 s for `proxyv2`.

**Why:** each run of the CD signed again the copies of others, which never change, and after fifteen runs each had 30 objects. Whoever looks for a signature goes through all of them. In kind it wasn't seen: there were few when it was measured (fault 62), and with a single copy of Kyverno an image is looked for less often.

**What it would cost:** runs of B and D that aren't valid, and an H4b that grows with each run of the CD.

**Signals:** `FailedCreate` with «failed calling webhook … require-signature … context deadline exceeded», at 30 s; in the log of Kyverno, one «skipping referrer» after another for the same image; many objects in the registry for one digest (`/v2/<image>/referrers/<digest>`).

**Fix:** the CD signs only what isn't signed yet, and the copies of others begin again with another name ([ADR 0044](adr/0044-an-image-is-signed-once.md)).

## 75. A shop that hangs for longer than its own deadline

**Not provoked on purpose: found in AKS** on 29 December 2026, in the short round. The noisy neighbor next to `frontend` in A, at 48 page loads a second, twice, and neither run was valid: k6 didn't send 856 and 737 of the page loads that it was asked for.

- **The neighbor doesn't slow the shop down here, it takes it down.** 62 and 70 of every 100 pages of the witness failed while it was on, and none before nor after. In kind the same neighbor made the slowest pages 5.6 to 8.5 times slower, and no page failed.
- **`frontend` was left with a quarter of its CPU:** 0.04 CPU for its app where it used 0.18, and it spent 60 % of the time waiting for one; its proxy, 0.13 where it used 0.29. The neighbor took 1.5 of the 2 CPUs of the machine. In A nothing of the shop reserves CPU, and the neighbor reserves 200m.
- **Nobody was there to cut at 5 s.** That deadline belongs to `frontend`, which needs CPU to keep it. Some 2,000 page loads of each run waited until k6 gave up, at 10 s.
- **k6 had users for waits of 5 s,** 336 of them at this rate (fault 36). With each one stuck for 10 they ran out, and what came next was never sent.

**What it would cost:** every run of the neighbor in A not valid, three attempts each, and H3 without one of its two sides.

**Signals:** `Insufficient VUs, reached 336 active VUs` in the log of k6; page loads with status 0, which is no answer at all, next to the 504 of `frontend`; a p95 of exactly 10,000 ms.

**Fix:** the users are counted with what k6 waits, 10 s, and not with the deadline of the shop ([`k6/lib/run.js`](../k6/lib/run.js)): 624 at the rate of the campaign. With them, the neighbor again in AKS, in A, C and D: the three runs valid, nothing lost, at most 455 users busy at once, and k6 with 439 MiB of its 1 GiB. In A, 75 of every 100 pages of the witness failed; in C, with a second `frontend` in the other machine, none did, and the slowest were 22 times slower; in D, 1.08 times. What the neighbor does isn't put right: it is the result. A p95 that isn't there, because too many pages failed, counts as worse than any ([ADR 0032](adr/0032-the-analysis-of-the-campaign.md)).
