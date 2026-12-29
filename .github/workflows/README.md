# GitHub Actions Workflows

*[Español](README.es.md)*

They only read the repository, but for the two jobs of `cd.yaml` and those that get into Azure, and each one says next to it what it may do and why. No password of any cloud is kept here: GitHub signs who each job is, and Azure and the registry believe that. Every action is fixed by its SHA.

- [ci.yaml](ci.yaml): in every pull request and in `main`. Its last job, `ci`, is the check that a pull request has to pass, and waits for the others:
  - **The ten services,** a job for each one. Tests, coverage and data races (Go) block; the linter, the format and `govulncheck` only warn ([the note](../../docs/notas/ci.md)).
  - **`shop`** builds the ten images, tries the whole shop with them ([`e2e/`](../../e2e/README.md)) and scans them with Trivy, which only informs.
  - **`platform`** checks, without a cluster nor an account, what is deployed and what is created in Azure ([`ci/`](../../ci/README.md)).
  - **`analysis`** checks that the analysis of the campaign still says the same ([`analysis/`](../../analysis/README.md)).
- [cd.yaml](cd.yaml): when something of an image is merged into `main`. It builds, tries, scans and signs the images, and opens the pull request with their digests ([`ci/`](../../ci/README.md#the-images)).
- [staging.yaml](staging.yaml): by hand, during a session in Azure. It tries that pull request in the cluster of AKS ([`ci/`](../../ci/README.md#the-staging)).
- [infra.yaml](infra.yaml): by hand. It creates and destroys the cluster and Argo CD in Azure ([`terraform/`](../../terraform/README.md)).
- [experiment.yaml](experiment.yaml): by hand. A session of the campaign in AKS, a job for each round ([`campaign/`](../../campaign/README.md#from-github)).

The author approves each job that gets into Azure, in the page of the run.
