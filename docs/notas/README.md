# Notes

*[Español](README.es.md)*

One short note per block of Tasks 4 to 14: what the topic is, how it fails and how it is measured. The faults provoked in each block are in the [fault catalog](../fault-catalog.md).

| Note | Block |
|---|---|
| [workloads.md](workloads.md) | Deployments, ReplicaSets, rollouts, probes and how a pod stops |
| [resources.md](resources.md) | Requests and limits, QoS classes, CPU throttling, `OOMKilled`, quotas and noisy neighbors |
| [scheduling.md](scheduling.md) | How the scheduler places pods, node affinity, taints and tolerations, the spread of replicas, PDBs and drains |
| [network.md](network.md) | Services and how Cilium resolves them without kube-proxy, DNS with CoreDNS, and NetworkPolicies |
| [resilience.md](resilience.md) | Replicas without the mesh, gray failures, the resilience factor by hand, the kill of E2 and the probes on a restart |
| [security.md](security.md) | RBAC and the token of a pod, Pod Security Admission, Kyverno, the security factor by hand and what it adds to the recovery |
| [mesh.md](mesh.md) | Istio in sidecar mode on Cilium, retries, the circuit breaker against a gray failure, the earlier faults with the sidecar, and what the mesh costs |
| [mesh-security.md](mesh-security.md) | The mesh with the security factor: the proxy under the admission, the NetworkPolicies of the mesh, mTLS `STRICT`, `AuthorizationPolicy`, lateral movement layer by layer, and what it costs |
| [kustomize.md](kustomize.md) | Kustomize: the base of the four scenarios, seeing what it generates before applying it, what it gets wrong without a word, and the limit of gRPC streams with the mesh |
| [scenarios.md](scenarios.md) | The four scenarios with Kustomize: components and overlays, what the namespace changes, what each factor adds, where it fails without a word, and the validation in kind |
| [observability.md](observability.md) | The node pools, Prometheus and Grafana: series, scrapes and rates, where each metric comes from without instrumenting the code, the queries of each hypothesis, the custom metrics, the dashboards as code and the export, and where a query lies without an error |
| [load.md](load.md) | The load of the experiment with k6: open and closed models, coordinated omission, the user who watches, k6 inside the cluster and as a bottleneck, its metrics in Prometheus, the two recovery times, saturation and the calibration of the rate |
| [chaos.md](chaos.md) | The faults of the experiment with Chaos Mesh: an experiment as an object, its controller and its agent, how far it reaches, the pod-kill (E2) and the gray failure (E2b), a run with its fault, what counts as recovery when no pod is replaced, and where it does nothing without a word |
| [argocd.md](argocd.md) | GitOps with Argo CD: what an application, an app-of-apps and an ApplicationSet are, what Synced and Healthy say and what they don't, what it undoes, deletes and misses, how far it reaches, why the tools follow git by themselves and the scenarios don't, a Prometheus with only what is read, and what it costs |
| [isolation.md](isolation.md) | The isolation of the experiment (E3): lateral movement and how a "no" is checked, how the kernel shares the CPU of a node, what requests, limits, a `LimitRange` and a quota do with a noisy neighbor, the neighbor designed by measuring, the number that says what it cost, and where it fails without a word |
| [pilot.md](pilot.md) | The pilot: the whole campaign in small, why a run is repeated and in which order, when one doesn't count, E1 and the price of each thing, how much a number varies and how many rounds that asks for, what the hours do, and the faults of the method it found |
| [analysis.md](analysis.md) | The analysis of the campaign: what a p-value is, Mann-Whitney, TOST and Holm with a small example, whether the two factors mix, infinity for a number worse than any, what the pilot says of each hypothesis, and what five rounds can say and two can't |
| [experiment.md](experiment.md) | The pipeline of the experiment: a session of the campaign from GitHub, a round in each job, how each one gets into the cluster and where what it measured is kept, and how a workflow is tried before it is in `main` |
| [autoscaling.md](autoscaling.md) | The autoscaler of a Deployment, as a demo out of the experiment: what it reads and where from, a share of what is reserved and the proxy in it, how late it arrives, what it gives when the brake is elsewhere, and Argo CD fighting it |
| [ci.md](ci.md) | The CI of the ten services: one shape for five languages, what blocks a pull request and what informs, why nothing that is compiled is kept, the last check, and where a CI is green without having checked anything |
| [ci-platform.md](ci-platform.md) | The CI of everything else: the ten images built once, tried and scanned, what a CI does with vulnerabilities, what can be known of Kubernetes without a cluster and what can't, and where each tool is green without having looked |
| [terraform.md](terraform.md) | The infrastructure in Azure, without creating it: how Terraform thinks and what its state is, what a cluster of AKS is inside and what is paid for, how GitHub gets in without a password, how an identity is tried and what escapes in a public log, what can be known before anything exists and what can't, what nobody noticed when it was broken, and where it fails without a word |
| [azure-session.md](azure-session.md) | A session in Azure, prepared in kind: what can be different in a Kubernetes that Microsoft runs, how to know that a network, a mesh and some metrics work and aren't just installed, what kind can rehearse and what it can't, how a session that costs money is prepared, what was broken and who noticed, and where a «yes» hasn't looked at anything; and the two sessions, as they went: what AKS answered, what Microsoft puts in the machines, where the rehearsals were wrong, and what was put right before the campaign |
| [cd.md](cd.md) | The CD: what goes out and when, what a signature says and what it doesn't, signing without a key, who may write and sign, the images of others, a public registry, and what asking for a signature costs a new pod |
