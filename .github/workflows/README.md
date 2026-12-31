# The workflows of GitHub Actions

*[Español](README.es.md)*

**GitHub Actions** is the CI system of GitHub. A **workflow** is a file of this folder that says when it runs and which **jobs** it has. A job is a list of steps that runs on a new machine of GitHub, and an **action**, code of others that a step reuses.

| Workflow | When | What it does | Takes |
|---|---|---|---|
| [`ci.yaml`](ci.yaml) | In every pull request and in `main` | Checks everything, and decides whether it can be merged | 3-4 min |
| [`cd.yaml`](cd.yaml) | When something that goes into an image is merged into `main` | Builds, tests, scans and signs the images, and opens the pull request with their digests ([more](../../ci/README.md#the-images)) | ~6 min |
| [`staging.yaml`](staging.yaml) | By hand, in a session in Azure | Tests that pull request in the cluster of AKS ([more](../../ci/README.md#the-staging)) | ~3 min |
| [`infra.yaml`](infra.yaml) | By hand | Creates and destroys the cluster and Argo CD in Azure ([more](../../terraform/README.md)) | ~10 min |
| [`experiment.yaml`](experiment.yaml) | By hand, in a session in Azure | A session of the campaign in AKS, a job for each round ([more](../../campaign/README.md#from-github)) | ~3 h 35 min per round |

## See them and launch them

In the page of [Actions](https://github.com/pgr866/microservices-demo/actions): the workflow is chosen on the left; inside a run, each job and its log. **Those that get into Azure wait there until the author approves them** (*Review deployments*). The same from the terminal:

```sh
gh run list -R pgr866/microservices-demo -L 10               # the last runs, and how they ended
gh run watch -R pgr866/microservices-demo                    # follows one that is going on
gh run view -R pgr866/microservices-demo --log-failed        # the log of what failed
gh workflow run infra.yaml -R pgr866/microservices-demo      # launches one by hand; infra, with nothing else, only plans
```

`-R` is needed because the repository is a fork, and `gh` points at Google's by default.

## The CI

Four kinds of job, and one that sums them up:

- **The ten services,** in parallel: a **matrix**, a job written once and run with different values. Five languages without five pipelines, because each service has a `Dockerfile.dev` with the same stages ([the note](../../docs/notes/ci.md)).
- **`shop`** builds the ten images only once, tests the whole shop with them ([`e2e/`](../../e2e/README.md)) and scans them: what is tested is what is scanned.
- **`platform`** checks, without a cluster and without an account, what is deployed and what is created in Azure ([`ci/`](../../ci/README.md)).
- **`analysis`** checks that the analysis of the campaign still says the same ([`analysis/`](../../analysis/README.md)).
- **`ci`** is the **required check:** without it, GitHub doesn't let anyone merge. It only passes if the others ended well.

| Blocks | Informs |
|---|---|
| A test that fails, no test running, not compiling | The linter and the format |
| The coverage under its minimum | The vulnerabilities of the Go code (`govulncheck`) |
| A data race (Go): two goroutines that use the same memory at once | The vulnerabilities of the images (Trivy) |
| The tests of the shop, all of `platform` and `analysis` | |

**Three decisions:**

- **`ci` always runs** (`if: always()`). Without that it would be skipped when a job fails, and GitHub takes a skipped check as good: with 8 services in red, it could have been merged.
- **No filter by path:** a required check that never runs leaves the pull request waiting forever.
- **No cache of what is compiled:** it saved about a minute, and needed two actions that are hard to explain.

## The security

- **No password of any cloud.** GitHub signs who each job is, and Azure and the registry trust that ([how](../../terraform/README.md#github-gets-in-without-a-password)).
- **The actions, pinned by the SHA of their commit** and not by a tag such as `v7`: a tag can be moved to other code, which would run with the permissions of the job.
- **Each job has just the permissions it needs.** They only read the repository, but for the two of `cd.yaml` and those that get into Azure, and each one says next to it what it may do and why.
- **The one that signs doesn't share its job with code of others:** in that job there is only `actions/checkout`. The one that writes in the repository is another job.
- **The `azure` environment** requires the approval of the author and only admits `main`.
