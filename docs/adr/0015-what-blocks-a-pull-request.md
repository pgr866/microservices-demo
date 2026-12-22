# 0015. What blocks a pull request, and the images that it builds

- Status: Accepted; who reads the workflow is `ci/checks.py` and not the last check, since [0035](0035-a-ci-of-actions.md)
- Date: 2026-12-04

## Context

The second half of the CI builds the ten images, tries the whole shop and looks for known vulnerabilities ([note](../notas/ci-platform.md)). Two things had to be decided for all of it: what stops a pull request, and whether what is tried is what is scanned.

A vulnerability is published on any day, about code that nobody has touched. Trivy ends with 0 whatever it finds and, if it is told to fail, with the same 1 as when it couldn't download its list.

## Decision

**What only the pull request can change, blocks:** an image that can't be built, a test of the shop, anything in the manifests. **What changes by itself, informs:** Trivy and `govulncheck`, in yellow and with the job green. The CD will block with the critical ones, because there it is decided whether an image goes out.

**A scanner that didn't look is never one that found nothing.** Trivy is told to end with 10 if it finds something, and whatever isn't 0 or 10 is "not scanned". Its report has to have read the packages of the system and the libraries of each image.

**The images are built once, in one machine,** which tries them and then scans them. `e2e/compose.yaml` says how, and the CD will use it with the name of its registry. Ten machines would save a minute at most, and move 260 MB between them.

**The last check reads the workflow,** and fails with a job that isn't in its `needs`, one with `continue-on-error`, or another workflow that runs in the pull requests.

## Consequences

- Every pull request takes 2 min and a half instead of one, also one that only touches a document.
- A vulnerability can be in `main` for as long as nobody looks at the summary. Building again cures most of them, and the CD does.
- In the CD, Trivy needs its own exit code too: with `--exit-code 1`, a download that fails would look like a critical vulnerability.
- A new workflow for the pull requests isn't possible without a job in `ci.yaml`, except for the two inherited ones.
