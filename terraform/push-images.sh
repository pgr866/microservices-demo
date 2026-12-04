#!/usr/bin/env bash
# The ten images of the shop, from this computer to the registry of Azure, and the component that has AKS use them, each
# one by its digest: the same one that the CD will write (Task 10). For the first session, when there is no CD yet.
#
#   az acr login --name "$(terraform -chdir=terraform/registry output -raw name)"
#   terraform/push-images.sh "$(terraform -chdir=terraform/registry output -raw login_server)"
#
# It writes kustomize/components/images-acr/kustomization.yaml. Argo CD only sees what is on GitHub: it goes in a branch,
# which is the revision of the session (README.md#the-first-session).
set -euo pipefail
cd "$(dirname "$0")/.."

[[ $# == 1 ]] || { sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//' && exit 2; }
IMAGES=$1/boutique TAG=$(git rev-parse --short=12 HEAD)
export IMAGES TAG
# The tag says a commit, so the images have to be those of that commit.
[[ -z $(git status --porcelain -- src e2e/compose.yaml) ]] || { echo "src/ has changes that aren't in any commit" >&2 && exit 1; }

docker compose -f e2e/compose.yaml build

component=kustomize/components/images-acr
mkdir -p $component
{
  cat <<YAML
# The images of the shop in AKS, from the registry of Azure, each one by its digest. Argo CD adds it to every scenario when
# the cluster is the one of AKS (argocd/scenarios). Written by terraform/push-images.sh, from the commit $TAG.
apiVersion: kustomize.config.k8s.io/v1alpha1
kind: Component
images:
YAML
  for service in src/*/; do
    service=$(basename "$service")
    docker push --quiet "$IMAGES/$service:$TAG" >&2
    digest=$(docker image inspect "$IMAGES/$service:$TAG" --format '{{range .RepoDigests}}{{println .}}{{end}}' |
      grep "^$IMAGES/$service@" | sed 's/.*@//')
    [[ $digest =~ ^sha256:[0-9a-f]{64}$ ]] || { echo "$service: the registry gave no digest" >&2 && exit 1; }
    printf -- '- name: boutique/%s\n  newName: %s\n  digest: %s\n' "$service" "$IMAGES/$service" "$digest"
  done
  cat <<YAML
patches:
# In kind they are loaded into the nodes and never downloaded. redis-cart, from Docker Hub, is downloaded already.
- target:
    kind: Deployment
    labelSelector: app!=redis-cart
  patch: |-
    - op: replace
      path: /spec/template/spec/containers/0/imagePullPolicy
      value: IfNotPresent
YAML
} >$component/kustomization.yaml.new
mv $component/kustomization.yaml.new $component/kustomization.yaml
echo "written: $component/kustomization.yaml"
