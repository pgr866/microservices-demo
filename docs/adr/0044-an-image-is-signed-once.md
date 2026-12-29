# 0044. An image is signed once, and the copies of others have a folder of their own

- Status: Accepted. Changes the signature of [0023](0023-what-a-signature-says.md) and [0038](0038-the-tools-check-and-sign.md): who signs and what it says stay the same
- Date: 2026-12-29

## Context

Each run of the CD signed the fourteen images: the ten of the shop, which it has just built, and the copies of the four of others, which are the same as in the run before. After fifteen runs, the proxy of Istio, k6 and `stress-ng` had 30 objects each next to them, a signature and a list of what they carry for each run.

Kyverno reads them one by one to look for one that is worth something. In AKS, with a copy of Kyverno that hadn't seen the image: ~6 s with 2, ~8 s with 6, and more than its 30 s with 30, so it refused the pod (fault 74). The proxy is in every pod of B and D. H4b would have measured how many times the CD had run, and a run of E3 had already been lost.

## Decision

**The CD only signs what doesn't have its signature yet** (`ci/publish.sh`): it asks `cosign`, with the same identity that Kyverno believes. The signature goes after the list of what the image carries, so what is signed has both.

**The copies of others go in `boutique/others/`,** where each one begins with one signature. The digest is the same, and so is the image.

**The old copies stay where they are.** Nothing uses them any more, and what is deleted from a registry doesn't come back.

## Consequences

- **A copy of others changes in two pull requests,** as until now: first the list (`ci/mirrors.txt`), so that the CD copies and signs it, and then who uses it.
- **The CD takes about a minute more,** to ask for each image.
- **An image whose signature is there is scanned all the same:** a new critical vulnerability stops the CD as before.
- **What H4b measures in AKS** is the time of two objects for each image, always the same.
