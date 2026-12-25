# The image of the pipeline of the experiment. The code isn't in it: it comes from the checkout, at /repo.

# The jobs plan and round. The GNU tools, because the scripts were written with them (date with milliseconds, sed -i).
FROM python:3.15.3-alpine3.25@sha256:13776e2caf0d34b5e76aedb7cec8682d4912b694e2cfda15ec7391124c1d211b AS pipeline
RUN apk add --no-cache bash coreutils sed grep gawk git gettext-envsubst
# The version of the cluster, as in ci/Dockerfile.
COPY --from=registry.k8s.io/kubectl:v1.36.4@sha256:b8d523e7b8cdc5e3caa0f8891ee9f504abf137dec786e6e0ddd33e4f272c2f13 /bin/kubectl /usr/local/bin/
# Without one of the commands of the scripts, the image isn't built (fault 69).
RUN for tool in bash envsubst kubectl git python3 awk xargs timeout tr wc; do command -v "$tool" >/dev/null || { echo "$tool is missing" >&2; exit 1; }; done \
    && date -u +%3N | grep -qx '[0-9]\{3\}' || { echo "date doesn't give milliseconds" >&2; exit 1; }
# kubectl and git need a HOME, and whoever runs it (--user) has none.
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp
WORKDIR /repo
ENTRYPOINT ["python3", "campaign/pipeline.py"]

# The rehearsal (rehearse.sh): what kind/up.sh needs, each thing by its hash.
FROM pipeline AS kind
RUN apk add --no-cache docker-cli
ADD --chmod=755 --checksum=sha256:aee6151561422756b764a4ae28e7f44cda5af5a9eead3cc9985112b1de8d8e0d \
    https://github.com/kubernetes-sigs/kind/releases/download/v0.33.0/kind-linux-amd64 /usr/local/bin/kind
# The Helm that Argo CD brings, as in ci/Dockerfile.
ADD --checksum=sha256:d1c0278d46beab79582d7e50f5b3dc206944ba8e577cde618513fd07daa53983 \
    https://get.helm.sh/helm-v4.3.2-linux-amd64.tar.gz /tmp/helm.tar.gz
ADD --checksum=sha256:b987ad0d195310d3fc96553aa7bcd41d1e97b64713ecdfee3eb48dd27e1ec7d7 \
    https://github.com/cilium/cilium-cli/releases/download/v0.20.3/cilium-linux-amd64.tar.gz /tmp/cilium.tar.gz
RUN tar -xzf /tmp/helm.tar.gz -C /usr/local/bin --strip-components 1 linux-amd64/helm \
    && tar -xzf /tmp/cilium.tar.gz -C /usr/local/bin cilium \
    && rm /tmp/helm.tar.gz /tmp/cilium.tar.gz
ENTRYPOINT ["campaign/rehearse.sh"]
