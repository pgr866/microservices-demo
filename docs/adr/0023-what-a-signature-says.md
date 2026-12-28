# 0023. A signature says that the CD of main built, tried and scanned that digest; and in B and D only that runs

- Status: Accepted; the registry of AKS is the one of GitHub too since [0027](0027-aks-reads-the-registry-of-github.md), and the CI doesn't keep the list of who may sign since [0038](0038-the-tools-check-and-sign.md)
- Date: 2026-12-05

## Context

Task 10: the images go out to a registry when something is merged into `main`, and Kyverno, in B and D, asks for their signature (`verifyImages`, part of the security factor). Until the second session in Azure the registry is the one of GitHub (GHCR), which is free for a public repository; then ACR, with only its address and the way in changed.

Four things had to be decided: what a signature means and when it is made, who may make it, what happens with the images of others that run in B and D, and whether the registry is public. And whether the policy goes into B and D at once, since it changes what H4b measures.

## Decision

**One job signs, [`cd.yaml`](../../.github/workflows/cd.yaml), from `main` only, and only when what goes into an image changes** (or by hand). It builds the ten images once, tries the shop with them, pushes them, scans them in the registry by their digest, and **signs all or none**: a critical vulnerability, a secret of any kind, or an image that Trivy couldn't read whole stops everything. Each signed image carries its list of contents (SBOM, CycloneDX, made by Trivy, with the libraries of `cartservice` from the list of its build).

**Without a key** (*keyless*, with `cosign`): GitHub signs a paper that says which job it is, Sigstore turns it into a certificate for ten minutes, and its public log writes down the signature. What is believed is the workflow at its branch, letter by letter: `https://github.com/pgr866/microservices-demo/.github/workflows/cd.yaml@refs/heads/main`.

**Next to the paper that signs, no code of others** but the action that downloads the repository, and no cache. The tools are fixed by their digest in `ci/Dockerfile`. The job has no environment and no secret: its token pushes to the packages of the repository, and its paper doesn't get into Azure, which believes only the environment `azure`.

**The images of others that run in B and D are copied to the same registry, as they are** (the same digest), scanned and signed in the same run: Redis, the proxy of Istio, k6 and the noisy neighbor. A signature of ours on them says that we looked at that digest, not that we wrote it.

**The registry is public** (decided by the author): kind and Kyverno read it with no password, it is free, and nothing in it is secret. The public log names each digest anyway.

**The policy asks for the signature of every image of the pod,** not only those of our registry, refuses, and refuses when Kyverno doesn't answer, with 30 s to answer. It only looks: it doesn't change the image, so it runs after istiod has added the proxy.

**First as a lab, then in B and D.** In this branch it is tried in a namespace of its own. The next one puts the images of the registry in the six scenarios of kind (the four have to run the same digest) and the policy in B and D, and repeats the short plan, or the pilot if the numbers move.

**The CI keeps it so** (`ci/jobs.toml`, until 0038): only the job that gets into Azure and this one may write or ask for their paper, each with its rules, and the policy has to believe only this job, of every image, with `Deny` and `Fail`. Tried by giving those things to others: 21 ways, each one noticed.

## Consequences

- **What it costs a pod, in kind:** 6.5 s the first one after Kyverno starts, 4.3 to 4.9 s the first one with an image that Kyverno hasn't seen, and ~2 ms after that, while it remembers it. In AKS, three copies of Kyverno with a memory each: the new pod of a pod-kill can pay the seconds, sometimes. The next branch measures it.
- **The number of H4b** ([ADR 0022](0022-the-time-of-the-admission.md)) divides what Kyverno took by the questions it was asked; with this policy there are two per pod. With the policy in B and D it has to divide by the pods.
- **The packages were born public and linked to the repository,** as the repository is, though GitHub's documentation says that a new one is born private (seen on the first run). A public package can't be made private again.
- **The public log keeps for good** the repository, its owner and their numbers, the workflow, the branch, the commit and the link to each run. All of it is already public on GitHub.
- **A new image of others in B or D** has to be on the list that the CD reads (`ci/mirrors.txt`, since [ADR 0025](0025-the-scenarios-run-the-images-of-the-registry.md)), or the CI fails; until the CD has copied and signed it, B and D won't run it.
- **A critical vulnerability with no fix stops the CD** until there is one, or until it is accepted with its reason in a file.
- **What only works in `main`** (the packages created by the token of the job, the signature with our name, what the public log keeps) was seen on the first runs after merging: the first one failed copying Redis, in a package that the copy itself had just created (fault 63), and the second one signed the fourteen. The public log keeps what was said above, and nothing else.
