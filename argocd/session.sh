#!/usr/bin/env bash
# A session with the scenarios: what they need, which isn't there at rest (Istio, Kyverno with its policies,
# the public entrance with cert-manager, and the list of scenarios, scenarios.yaml), up in the order it needs, and
# down without leaving anything. In AKS Terraform does both, with the whole cluster. See README.md.
#
#   argocd/session.sh start [revision] [production]   # a branch, a tag or a commit on GitHub, main; the scenario
#                                                      # that plays production, none by default (ADR 0029)
#   argocd/session.sh production <scenario|none>       # the production of the session that is open, changed
#   argocd/session.sh stop                             # also takes down the scenarios that are up
#
# The scenario that plays production follows the revision by itself, and the public entrance shows it. The campaign
# refuses to measure with one. With CONTEXT=boutique-aks, on that cluster and not on the one of kubectl.
set -euo pipefail
cd "$(dirname "$0")"

kubectl() { command kubectl ${CONTEXT:+--context "$CONTEXT"} "$@"; }

state() { # what Argo CD says of an application: its sync, its health and its last sync
  kubectl get application.argoproj.io "$1" -n argocd \
    -o jsonpath='{.status.sync.status} {.status.health.status} {.status.operationState.phase}'
}

wait_for() { # until a command says yes, or the time is up
  local what=$1 seconds=$2 began=$SECONDS
  shift 2
  until "$@"; do
    if ((SECONDS - began > seconds)); then
      echo "$what: not after $((seconds / 60)) min" >&2
      kubectl get application.argoproj.io -n argocd >&2
      exit 1
    fi
    sleep 5
  done
}

up() { [[ $(state scenarios) == "Synced Healthy Succeeded" ]] && kubectl get applicationset scenarios -n argocd >/dev/null 2>&1; }

reading() { # the scenarios read this revision
  [[ $(kubectl get applicationset scenarios -n argocd -o jsonpath='{.spec.template.spec.source.targetRevision}') == "$1" ]]
}

named() { # none or a scenario, as the parameter has it
  [[ $1 == none ]] && return
  [[ $1 == boutique-* ]] && echo "$1" || echo "boutique-$1"
}

start() {
  # none: no scenario follows git, and the entrance sends nowhere, as in the campaign, so that what comes from the internet
  # doesn't reach what is measured.
  local production
  production=$(named "${2:-none}")
  sed -e "s|targetRevision: main\$|targetRevision: ${1:-main}|" \
    -e "/- name: production\$/{n;s|value: .*|value: \"$production\"|}" scenarios.yaml |
    kubectl apply -f -
  # Over a session that is open, another branch at the same commit isn't rendered again: Argo CD keeps what it rendered by
  # commit, and the scenarios would go on reading the branch before (fault 65). Asked to read git again, it does.
  kubectl annotate application.argoproj.io scenarios -n argocd argocd.argoproj.io/refresh=hard --overwrite >/dev/null
  local began=$SECONDS
  # Its applications go up one wave after another, each once the one before is synced and healthy: 2 to
  # 4 min in kind.
  wait_for "the session" 900 up
  wait_for "the scenarios at ${1:-main}" 300 reading "${1:-main}"
  [[ -z $production ]] || wait_for "$production" 900 following "$production"
  echo "session up in $((SECONDS - began)) s, at ${1:-main}, production ${production:-none}: python3 argocd/scenario.py up boutique-a"
}

parameter() { # the value of a parameter of the application that holds the scenarios
  kubectl get application.argoproj.io scenarios -n argocd \
    -o jsonpath="{.spec.source.helm.parameters[?(@.name==\"$1\")].value}"
}

automated() { kubectl get application.argoproj.io "$1" -n argocd -o jsonpath='{.spec.syncPolicy.automated}'; }

following() { # the production follows git by itself, and is up: synced and healthy at the last commit that it read
  [[ -n $(automated "$1") ]] && [[ $(state "$1") == "Synced Healthy Succeeded" ]]
}

let_go() { [[ -z $(automated "$1") ]]; }

gone() { ! kubectl get namespace "$1" >/dev/null 2>&1; }

production() {
  # Only the value of the parameter changes, in place: in AKS the application has others (aks) that start doesn't know. «add»,
  # which also writes it where it isn't: Kubernetes keeps an empty value as no value at all.
  local new old index names i
  new=$(named "${1:?which scenario plays production, or none}")
  old=$(parameter production)
  if [[ $new == "$old" ]]; then
    echo "production is already ${new:-none}"
    return
  fi
  read -ra names <<<"$(kubectl get application.argoproj.io scenarios -n argocd -o jsonpath='{.spec.source.helm.parameters[*].name}')"
  index=-1
  for i in "${!names[@]}"; do [[ ${names[$i]} != production ]] || index=$i; done
  ((index >= 0)) || { echo "no session open, or one without the parameter production: start it again" >&2 && exit 1; }
  kubectl patch application.argoproj.io scenarios -n argocd --type json \
    -p "[{\"op\": \"add\", \"path\": \"/spec/source/helm/parameters/$index/value\", \"value\": \"$new\"}]" >/dev/null
  wait_for "the session" 300 up
  if [[ -n $old ]]; then
    # The one before stops following git, and is taken down, with its namespace: no production is none at all. The
    # ApplicationSet writes its application again, empty.
    wait_for "$old letting go of git" 300 let_go "$old"
    kubectl delete application.argoproj.io "$old" -n argocd --timeout=300s >/dev/null
    wait_for "$old taken down" 300 gone "$old"
    echo "$old: no longer production, and taken down"
  fi
  if [[ -n $new ]]; then
    # Argo CD deploys it by itself, from scratch if it wasn't up: up to 15 min in AKS, where each image is downloaded.
    wait_for "$new" 900 following "$new"
    echo "$new: production, at $(kubectl get application.argoproj.io "$new" -n argocd -o jsonpath='{.status.sync.revision}' | cut -c1-8)," \
      "following $(kubectl get application.argoproj.io "$new" -n argocd -o jsonpath='{.spec.source.targetRevision}') by itself;" \
      "the entrance goes to it"
  fi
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
  local crds
  mapfile -t crds < <(kubectl get crd -o name | grep -E '\.(istio\.io|kyverno\.io|wgpolicyk8s\.io|gateway\.networking\.k8s\.io|cert-manager\.io)$' || true)
  ((${#crds[@]} == 0)) || kubectl delete "${crds[@]}" >/dev/null
  echo "${#crds[@]} CRDs deleted"
  kubectl delete configmap -A -l istio.io/config=true | wc -l | xargs printf '%s ConfigMaps of istiod deleted\n'
  local left
  left=$(kubectl get namespace -o name | grep -E 'boutique-|istio-system|kyverno|cert-manager|entrance' || true)
  [[ -z $left ]] || { echo "still there: $left" >&2 && exit 1; }
}

case ${1:-} in
  start) start "${2:-main}" "${3:-none}" ;;
  production) production "${2:-}" ;;
  stop) stop ;;
  *) sed -n '2,12p' "$0" | sed 's/^# \{0,1\}//' && exit 2 ;;
esac
