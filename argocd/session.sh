#!/usr/bin/env bash
# A session with the scenarios: what they need, which isn't there at rest (Istio, Kyverno with its policies,
# the public entrance with cert-manager, and the list of scenarios, scenarios.yaml), up in the order it needs, and
# down without leaving anything. In AKS Terraform does both, with the whole cluster. See README.md.
#
#   argocd/session.sh start [revision] [production]   # a branch, a tag or a commit on GitHub, main; the scenario
#                                                      # that the public entrance shows, boutique-c, or none
#   argocd/session.sh stop                             # also takes down the scenarios that are up
set -euo pipefail
cd "$(dirname "$0")"

state() { # what Argo CD says of the application that holds them all: its sync, its health and its last sync
  kubectl get application.argoproj.io scenarios -n argocd \
    -o jsonpath='{.status.sync.status} {.status.health.status} {.status.operationState.phase}'
}

start() {
  # none: the entrance sends nowhere, as in the campaign, so that what comes from the internet doesn't reach what is measured.
  local production=${2:-boutique-c}
  [[ $production != none ]] || production=
  sed -e "s|targetRevision: main\$|targetRevision: ${1:-main}|" -e "s|value: boutique-c\$|value: \"$production\"|" scenarios.yaml |
    kubectl apply -f -
  local began=$SECONDS
  # Its applications go up one wave after another, each once the one before is synced and healthy: 2 to
  # 4 min in kind.
  until [[ $(state) == "Synced Healthy Succeeded" ]] && kubectl get applicationset scenarios -n argocd >/dev/null 2>&1; do
    if ((SECONDS - began > 900)); then
      echo "not up after 15 min:" >&2
      kubectl get application.argoproj.io -n argocd >&2
      exit 1
    fi
    sleep 5
  done
  echo "session up in $((SECONDS - began)) s, at ${1:-main}, the entrance to ${production:-nowhere}: python3 argocd/scenario.py up boutique-a"
}

stop() {
  # With it, the applications it holds, and the objects of each one. The ApplicationSet lets go of its
  # applications when it is deleted (create-update, scenarios/templates/scenarios.yaml), and some outlive
  # it, with their shop if it was up: these are deleted by name.
  kubectl delete application.argoproj.io scenarios -n argocd --ignore-not-found --timeout=600s
  kubectl delete application.argoproj.io -n argocd -l app.kubernetes.io/part-of=scenarios --timeout=600s
  # What Argo CD leaves on purpose: the namespaces it made for a chart, and the CRDs, whose deletion takes
  # every object of their kind. And what istiod wrote by itself, its certificate in every namespace.
  kubectl delete namespace istio-system kyverno cert-manager entrance --ignore-not-found
  kubectl get crd -o name | grep -E '\.(istio\.io|kyverno\.io|wgpolicyk8s\.io|gateway\.networking\.k8s\.io|cert-manager\.io)$' |
    xargs -r kubectl delete | wc -l |
    xargs printf '%s CRDs deleted\n'
  kubectl delete configmap -A -l istio.io/config=true | wc -l | xargs printf '%s ConfigMaps of istiod deleted\n'
  local left
  left=$(kubectl get namespace -o name | grep -E 'boutique-|istio-system|kyverno|cert-manager|entrance' || true)
  [[ -z $left ]] || { echo "still there: $left" >&2 && exit 1; }
}

case ${1:-} in
  start) start "${2:-main}" "${3:-boutique-c}" ;;
  stop) stop ;;
  *) sed -n '2,8p' "$0" | sed 's/^# \{0,1\}//' && exit 2 ;;
esac
