#!/bin/sh
# Creates the kind cluster (if missing) with all that it needs: Cilium, Argo CD, and the tools and the list of scenarios
# that Argo CD reads from git. Safe to run again: it only applies what changed.
#
#   kind/up.sh [revision]    # the branch, tag or commit of GitHub that Argo CD follows; main if none is given
set -eu
cd "$(dirname "$0")"

CLUSTER=boutique
CONTEXT="kind-$CLUSTER"
CILIUM_VERSION=1.19.11
ARGOCD_VERSION=10.20.4 # of its chart: Argo CD 3.6.4
REVISION=${1:-main}

for tool in docker kind kubectl helm cilium; do
  command -v "$tool" >/dev/null || { echo "Missing $tool (see README.md)" >&2; exit 1; }
done

# With 4 nodes the default inotify limits run out: pods then fail with
# "too many open files".
if [ "$(cat /proc/sys/fs/inotify/max_user_instances)" -lt 512 ] ||
  [ "$(cat /proc/sys/fs/inotify/max_user_watches)" -lt 524288 ]; then
  echo "Warning: inotify limits below what kind needs (see README.md)" >&2
fi

# With no clusters, kind says so on stderr; that's not an error here.
if ! kind get clusters 2>/dev/null | grep -qx "$CLUSTER"; then
  kind create cluster --config cluster.yaml
fi

helm upgrade --install cilium cilium \
  --repo https://helm.cilium.io --version "$CILIUM_VERSION" \
  --kube-context "$CONTEXT" --namespace kube-system \
  --values ../values/kind/cilium-values.yaml

# --wait prints the whole status again every few seconds until Cilium is up
# (on a new cluster each node downloads its image first): show only the last.
echo "Waiting for Cilium..."
if ! cilium status --context "$CONTEXT" --wait >/dev/null; then
  cilium status --context "$CONTEXT" >&2
  exit 1
fi
cilium status --context "$CONTEXT"
kubectl --context "$CONTEXT" wait --for=condition=Ready nodes --all --timeout=2m

helm upgrade --install argocd argo-cd \
  --repo https://argoproj.github.io/argo-helm --version "$ARGOCD_VERSION" \
  --kube-context "$CONTEXT" --namespace argocd --create-namespace \
  --values ../values/argocd-values.yaml --wait --timeout 15m

# What Argo CD may do, and what it has to install: from here on it does it by itself.
kubectl --context "$CONTEXT" apply -f ../argocd/projects.yaml
for app in tools scenarios; do
  sed "s|targetRevision: main\$|targetRevision: $REVISION|" "../argocd/$app.yaml" |
    kubectl --context "$CONTEXT" apply -f -
done
# If they followed another branch before, Argo CD has to be told to read git again (fault 65).
kubectl --context "$CONTEXT" annotate application.argoproj.io tools scenarios -n argocd \
  argocd.argoproj.io/refresh=hard --overwrite >/dev/null
echo "Argo CD is installing the tools, a few minutes. To see them: kubectl get applications -n argocd"
