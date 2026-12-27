# 0025. The scenarios of kind run the images of the registry, B and D ask for their signature, and Kyverno's time is counted per pod

- Status: Accepted; since 2026-12-22 the base takes the component of the images itself, and nothing runs images built on this computer; and since [0038](0038-the-tools-check-and-sign.md) the component is written by the job that signs, right after signing (`ci/publish.sh`), and the list of the images of others is `ci/mirrors.txt`
- Date: 2026-12-06

## Context

The first block of Task 10 publishes and signs, from `main`, the ten images of the shop and the four of others that run in B and D, and tried the policy that asks for that signature in a lab ([ADR 0023](0023-what-a-signature-says.md)). Until then the scenarios of kind ran images built on this computer (`boutique/<service>:local`), which nobody signs, and Redis, the proxy of Istio, k6 and the noisy neighbor from where their authors publish them.

Three things had to be decided to put the policy in B and D: where the scenarios name their images, how the images of others reach a registry that the CD signs, and what H4b counts, now that Kyverno is asked twice about each pod of B and D ([ADR 0022](0022-the-time-of-the-admission.md) divided by the questions).

## Decision

**The six scenarios of kind run the images of the registry, all of them, by their digest:** a component (`kustomize/components/images-ghcr`) points the names of the base at the images that the CD signed from a commit, and the ApplicationSet adds it to the six, as it adds that of ACR in AKS. The four keep running the same images. The base, and the shop by hand, go on with the images built here.

**The component is written by a script that checks each signature before writing it** (`ci/component.py`): a digest that the CD of `main` didn't sign never gets into git. The same script will be the one that the CD runs in its pull request ([ADR 0024](0024-the-images-reach-git-by-a-pull-request.md)).

**The images of others are named by the copy that the CD keeps,** with the same digest as their author's, and where each one comes from is on a list (`ci/mirrors.toml`), which is what the CD copies. Redis by the component, since the base and the shop by hand still name it where it comes from; the proxy, k6 and the neighbor in their own files.

**The policy goes into B and D,** next to the other three, with Argo CD. The rule of images by digest loses its exception for the images built here: no scenario runs them any more.

**The number of H4b is Kyverno's time divided by the pods that istiod admitted,** not by the questions that Kyverno answered. Each pod of B and D asks it twice, once for the three policies and once for the signature, and its counters say how long each question took, not about which pod. istiod admits each pod of the four scenarios once. It replaces the denominator of ADR 0022; the rest of that decision stands.

**The short plan has the pod-kill in B and D too** (6 runs, ~23 min), since it is where the admission changes.

## Consequences

- **Measured in kind, killing the pod of the catalog five times:** Kyverno 5.2 ms with the new pod in D and 5.3 in B (two questions each), against 3.3 and 8.9 of one question before; the whole creation of the pod, 35-46 ms. The signature is in Kyverno's memory: it was seen when the scenario was deployed.
- **In the short plan, one run each:** Kyverno 6.2 ms in B and 28.6 in D, in a minute in which the whole admission was slow (134 ms to create the pod). The user, served again 4.4 s after the kill in B and nothing in D, as in the pilot.
- **The first deployment of a scenario in a session is slower** (89 s in D, against 20 to 45 s): each node downloads the images, and Kyverno checks each signature for the first time. `campaign.py` puts the images on the nodes before the first run.
- **In AKS, three copies of Kyverno, each with its memory:** the new pod of a pod-kill can go to one that never saw its image, and pay 4 to 6 s. To be measured in the second session.
- **Applying a scenario by hand** (`kubectl apply -k`) gives the images built here: in B and D they are refused. A scenario is deployed with Argo CD, or rendered with its component.
- **A new image of others, or another version,** goes first in `ci/mirrors.toml`, so that the CD copies and signs it, and then in its file. The CI fails if they don't agree.
- **The CI checks the scenarios as Argo CD deploys them:** the policies over them, and the signature of every image that runs in B and D, which needs the registry and Sigstore.
