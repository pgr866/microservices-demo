#!/bin/bash
# Looks for known vulnerabilities and secrets in some images, with Trivy. In the CI it only informs, since a vulnerability is
# published on any day; in the CD (publish.sh) it stops the signature.
#
#   ci/scan.sh <folder for the reports> boutique/frontend:e2e boutique/adservice:e2e
#
# It ends with 1 if one has a critical vulnerability or a secret, or if Trivy saw no package in it: that isn't «nothing found».
set -euo pipefail
reports=$(mkdir -p "$1" && cd "$1" && pwd)
shift
docker build --quiet --target trivy --tag ci-trivy "$(dirname "$0")" > /dev/null
trivy() {
  docker run --rm --network host --volume /var/run/docker.sock:/var/run/docker.sock --volume "$HOME/.docker:/root/.docker:ro" \
    --volume ci-trivy:/root/.cache --volume "$reports:/reports" ci-trivy "$@" --quiet
}
stop=0
for image in "$@"; do
  name=$(basename "${image%@*}") && name=${name%%:*}
  echo "== $image"
  trivy image --scanners vuln,secret --image-config-scanners misconfig --list-all-pkgs --format json --output "/reports/$name.json" "$image"
  trivy convert --format table "/reports/$name.json"
  if ! trivy convert --severity CRITICAL --exit-code 1 "/reports/$name.json" > /dev/null || grep -q '"Secrets"' "$reports/$name.json" ||
    ! grep -q '"Packages"' "$reports/$name.json"; then
    echo "^ this one doesn't pass"
    stop=1
  fi
done
exit "$stop"
