# The image of the pipeline of the experiment (campaign/pipeline.py, .github/workflows/experiment.yaml): what the scripts of
# the experiment use on the computer of the author, each tool fixed by its digest or its hash. Outside what the CD builds and
# signs: nothing of this runs in the cluster. The code isn't in it: it comes from the checkout, mounted at /repo.

# The jobs plan and round: Python, kubectl, git for the commit that is measured, envsubst for the Jobs of k6/run.sh, and the
# GNU tools that the scripts were written with (date with milliseconds, sed -i), not those of Alpine.
FROM python:3.15.2-alpine3.24@sha256:0f9552bb28711333da16915ec146f5e6bb44a7fdac9ced15dc17c2e0206346dd AS pipeline
RUN apk add --no-cache bash coreutils sed grep gawk git gettext-envsubst
# The version of the cluster (kind/cluster.yaml, terraform/cluster), the same as in ci/Dockerfile.
COPY --from=registry.k8s.io/kubectl:v1.36.4@sha256:b8d523e7b8cdc5e3caa0f8891ee9f504abf137dec786e6e0ddd33e4f272c2f13 /bin/kubectl /usr/local/bin/
# Every command that the scripts of the experiment run, here, or the image isn't built: a desktop has many without saying so,
# and one that is missing in the middle of a pipe passes nothing on (fault 69).
RUN for tool in bash envsubst kubectl git python3 awk xargs timeout tr wc; do command -v "$tool" >/dev/null || { echo "$tool is missing" >&2; exit 1; }; done \
    && date -u +%3N | grep -qx '[0-9]\{3\}' || { echo "date doesn't give milliseconds" >&2; exit 1; }
# HOME: whoever runs it isn't in /etc/passwd (--user), and kubectl and git keep files there.
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp
WORKDIR /repo
ENTRYPOINT ["python3", "campaign/pipeline.py"]

# The rehearsal (campaign/rehearse.sh): kind inside the machine of GitHub, with the Docker of the machine, and what
# kind/up.sh, Argo CD and a session ask for. The versions of the computer of the author (kind/README.md); each one, by the
# hash that its project publishes.
FROM pipeline AS kind
RUN apk add --no-cache docker-cli
ADD --chmod=755 --checksum=sha256:aee6151561422756b764a4ae28e7f44cda5af5a9eead3cc9985112b1de8d8e0d \
    https://github.com/kubernetes-sigs/kind/releases/download/v0.33.0/kind-linux-amd64 /usr/local/bin/kind
# The Helm of ci/Dockerfile, the one that Argo CD 3.6.4 brings.
ADD --checksum=sha256:d1c0278d46beab79582d7e50f5b3dc206944ba8e577cde618513fd07daa53983 \
    https://get.helm.sh/helm-v4.3.2-linux-amd64.tar.gz /tmp/helm.tar.gz
ADD --checksum=sha256:b987ad0d195310d3fc96553aa7bcd41d1e97b64713ecdfee3eb48dd27e1ec7d7 \
    https://github.com/cilium/cilium-cli/releases/download/v0.20.3/cilium-linux-amd64.tar.gz /tmp/cilium.tar.gz
RUN tar -xzf /tmp/helm.tar.gz -C /usr/local/bin --strip-components 1 linux-amd64/helm \
    && tar -xzf /tmp/cilium.tar.gz -C /usr/local/bin cilium \
    && rm /tmp/helm.tar.gz /tmp/cilium.tar.gz
ENTRYPOINT ["campaign/rehearse.sh"]
