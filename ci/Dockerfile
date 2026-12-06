# The tools of the CI, each one fixed by its digest, so that it checks with the same ones today, in a year and
# on any machine, and never with those that the runner of GitHub happens to have. See README.md.

# Vulnerabilities, on its own: images.py runs it against the Docker of the machine.
FROM aquasec/trivy:0.76.2@sha256:8f6bb947dbc528902e11f2f5be52f7b519f6a39d5d148f41166f2040499768fb AS trivy

# The CD (publish.py, .github/workflows/cd.yaml): cosign signs each image with the identity of the job that runs it, and
# checks the signature as Kyverno will.
FROM ghcr.io/sigstore/cosign/cosign:v3.1.6@sha256:7d08ec40d6f6fd9ced81a498c367ee6d4dd90d73218f58a791f78661bdbef769 AS cosign

# What there is in Azure: the version that the state is written with (terraform/*/versions.tf).
FROM hashicorp/terraform:1.17.3@sha256:6d6999dfef9c3b8c2e2b34bd13cd8c5f856b17565933d505c62add4893891a0f AS terraform

# The job that gets into Azure (.github/workflows/infra.yaml), with what it needs and nothing else.
FROM python:3.15.2-alpine3.24@sha256:0f9552bb28711333da16915ec146f5e6bb44a7fdac9ced15dc17c2e0206346dd AS infra
COPY --from=terraform /bin/terraform /usr/local/bin/
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp
WORKDIR /repo
ENTRYPOINT ["python3", "azure/infra.py"]

FROM python:3.15.2-alpine3.24@sha256:0f9552bb28711333da16915ec146f5e6bb44a7fdac9ced15dc17c2e0206346dd AS helm
# The version that Argo CD 3.6.4 brings: it is the one that renders the charts in the cluster.
ADD --checksum=sha256:d1c0278d46beab79582d7e50f5b3dc206944ba8e577cde618513fd07daa53983 \
    https://get.helm.sh/helm-v4.3.2-linux-amd64.tar.gz /tmp/helm.tar.gz
RUN tar -xzf /tmp/helm.tar.gz -C /usr/local/bin --strip-components 1 linux-amd64/helm

FROM python:3.15.2-alpine3.24@sha256:0f9552bb28711333da16915ec146f5e6bb44a7fdac9ced15dc17c2e0206346dd AS platform
# bash and jmespath, for terraform/bootstrap.sh and the az that checks.py makes up for it; git, for kustomize to read the
# definitions of Gateway API where Argo CD reads them.
RUN apk add --no-cache bash jq git \
    && echo 'jmespath==1.0.1 --hash=sha256:02e2e4cc71b5bcab88332eebf907519190dd9e6e82107fa7f83b1003a6252980' > /tmp/requirements.txt \
    && pip install --no-cache-dir --require-hashes --requirement /tmp/requirements.txt
# Renders Kustomize, and turns YAML into JSON. The version of the cluster (kind/cluster.yaml).
COPY --from=registry.k8s.io/kubectl:v1.36.4@sha256:b8d523e7b8cdc5e3caa0f8891ee9f504abf137dec786e6e0ddd33e4f272c2f13 /bin/kubectl /usr/local/bin/
COPY --from=helm /usr/local/bin/helm /usr/local/bin/
# Each field of each object against the schema of its kind.
COPY --from=ghcr.io/yannh/kubeconform:v0.8.0@sha256:faffaf43f95aa6425306e1ab8d6fcad72acb9049158f38e574c085ea1ec0f64e /kubeconform /usr/local/bin/
# Bad practices in the manifests.
COPY --from=stackrox/kube-linter:v0.8.3@sha256:f2bfce7879206d32f69ab6572c376f916643f54ca291ac38cf7d01ef591ff3f9 /kube-linter /usr/local/bin/
# The policies of Kyverno, without Kyverno. The version of argocd/scenarios/templates/kyverno.yaml.
COPY --from=ghcr.io/kyverno/kyverno-cli:v1.20.0@sha256:bd2b8b7c9d550ecf04e0bacaf351adce2f82ce67fd3f291075edcee7f8ab4ab4 /ko-app/kubectl-kyverno /usr/local/bin/kyverno
# The signatures of the images that run in B and D, as Kyverno checks them. The version of the CD.
COPY --from=cosign /ko-app/cosign /usr/local/bin/
# The rules of Prometheus and the queries of the dashboards.
COPY --from=prom/prometheus:v3.16.0@sha256:e04987641b57704f408e31f6373ba4138ecf27cb4a165d24aabb6c38fddd0f06 /bin/promtool /usr/local/bin/
# The scripts of the load, with the version that runs them (k6/job.yaml).
COPY --from=grafana/k6:2.3.0@sha256:9c2dee7f8ed74d317e4027c06a10f169b625638189de8d4555d0b3486a5aeb34 /usr/bin/k6 /usr/local/bin/
# What there is in Azure, and its known mistakes.
COPY --from=terraform /bin/terraform /usr/local/bin/
COPY --from=trivy /usr/local/bin/trivy /usr/local/bin/
# The workflows, the shell scripts and those in Python.
COPY --from=rhysd/actionlint:1.7.12@sha256:b1934ee5f1c509618f2508e6eb47ee0d3520686341fec936f3b79331f9315667 /usr/local/bin/actionlint /usr/local/bin/
COPY --from=koalaman/shellcheck:v0.12.0@sha256:58f379f5dc85dd049c9795f66706745f7cf9c8638f5149f4a5b87c0d42de4149 /bin/shellcheck /usr/local/bin/
COPY --from=ghcr.io/astral-sh/ruff:0.17.6@sha256:2671e9bf3e50c24a88e731f209f9bf01c0360da6857ae36bca680b222efc3528 /ruff /usr/local/bin/
COPY checks.py capacity.toml fake_aks.py fake_azure.py fake_infra.py fake_terraform.py jobs.toml kube-linter.toml refused-pod.yaml terraform.toml /ci/
# HOME: whoever runs it isn't in /etc/passwd (--user), and helm and kubectl keep files there.
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp KUBECONFIG=/dev/null
WORKDIR /repo
ENTRYPOINT ["python3", "/ci/checks.py"]
