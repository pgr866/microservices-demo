#!/bin/bash
# The CD, once the shop has been tried with the ten images (.github/workflows/cd.yaml): pushes them, with a copy of those of
# others, scans them and, only if every one passes, signs those that aren't signed yet. Then it writes their digests in the
# component that every scenario takes. Kyverno lets into B and D only what has the signature of the CD of main.
#
#   IMAGES=ghcr.io/pgr866/boutique TAG=<the commit> ci/publish.sh      # what it is given goes to cosign (README.md)
set -euo pipefail
cd "$(dirname "$0")/.."
: "${IMAGES:?where they go}" "${TAG:?the tag that they were built with}"

# A registry may refuse a push in passing, and a new package its first writes (fault 63).
again() { "$@" || { sleep 10 && "$@"; } || { sleep 30 && "$@"; }; }

echo "== Push"
again docker compose -f e2e/compose.yaml push --quiet
shop=() others=()
for folder in src/*/; do
  service=$(basename "$folder")
  shop+=("$IMAGES/$service@$(docker buildx imagetools inspect "$IMAGES/$service:$TAG" --format '{{.Manifest.Digest}}')")
done
while read -r name source; do
  again docker buildx imagetools create --tag "$IMAGES/$name" "$source"
  others+=("$IMAGES/${name%%:*}@${source#*@}")
done < <(grep -vE '^(#|$)' ci/mirrors.txt)

echo "== Scan, in the registry and by the digest that will be signed"
reports=$(mktemp -d)
ci/scan.sh "$reports" "${shop[@]}" "${others[@]}"

echo "== Attach to each one the list of what it carries, and sign them all"
docker build --quiet --target cosign --tag ci-cosign ci > /dev/null
cosign() {
  docker run --rm --network host --user "$(id -u):$(id -g)" --env HOME=/tmp --env DOCKER_CONFIG=/docker --env COSIGN_PASSWORD \
    --env ACTIONS_ID_TOKEN_REQUEST_URL --env ACTIONS_ID_TOKEN_REQUEST_TOKEN \
    --volume "$HOME/.docker:/docker:ro" --volume "$PWD:$PWD:ro" --workdir "$PWD" --volume "$reports:/reports:ro" ci-cosign "$@"
}
# Only those without it. An image of others is the same in each CD, and Kyverno reads one by one every signature that it finds:
# with 30, it doesn't finish in time and refuses the pod (fault 74). The signature goes last: who has it, has the list too.
signed() {
  cosign verify --certificate-oidc-issuer https://token.actions.githubusercontent.com \
    --certificate-identity https://github.com/pgr866/microservices-demo/.github/workflows/cd.yaml@refs/heads/main "$1" > /dev/null 2>&1
}
new=()
for image in "${shop[@]}" "${others[@]}"; do
  if signed "$image"; then echo "already signed: $image" && continue; fi
  name=$(basename "${image%@*}")
  docker run --rm --volume "$reports:/reports" ci-trivy convert --format cyclonedx --output "/reports/$name.cdx.json" "/reports/$name.json"
  cosign attest --yes "$@" --type cyclonedx --predicate "/reports/$name.cdx.json" "$image"
  new+=("$image")
done
if ((${#new[@]})); then cosign sign --yes "$@" "${new[@]}"; fi

{
  cat << END
# The images of the scenarios, by the digest that the CD of main signed from the commit $TAG, and Redis by our copy of it.
# Written by ci/publish.sh. The base takes it, so it is the same for every scenario, in kind and in AKS.
apiVersion: kustomize.config.k8s.io/v1alpha1
kind: Component
images:
END
  for image in "${shop[@]}"; do
    printf -- '- name: boutique/%s\n  newName: %s\n  digest: %s\n' "$(basename "${image%@*}")" "${image%@*}" "${image#*@}"
  done
  printf -- '- name: redis\n  newName: %s\n' "$IMAGES/others/redis"
} > kustomize/components/images-ghcr/kustomization.yaml
