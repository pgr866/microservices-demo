#!/usr/bin/env bash
# Opens and closes a session: what is only needed with a scenario (Istio, Kyverno, cert-manager and the public
# entrance) and the list of scenarios. In AKS, Terraform opens and closes it. See README.md.
#
#   argocd/session.sh start [revision] [production]   # a branch, tag or commit of GitHub, main by default; and the
#                                                     # scenario that plays production, none by default
#   argocd/session.sh production <scenario|none>      # changes it, with the session open
#   argocd/session.sh stop                            # also deletes the scenarios that are up
#
# With CONTEXT=boutique-aks, in that cluster and not in the one of kubectl.
set -euo pipefail
cd "$(dirname "$0")"

kubectl() { command kubectl ${CONTEXT:+--context "$CONTEXT"} "$@"; }

application() { # a field of an application of Argo CD
  kubectl get application.argoproj.io "$1" -n argocd -o jsonpath="$2"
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

ready() {
  [[ $(application "$1" '{.status.sync.status} {.status.health.status} {.status.operationState.phase}') == "Synced Healthy Succeeded" ]]
}

follows_git() { [[ -n $(application "$1" '{.spec.syncPolicy.automated}') ]]; }

let_go() { ! follows_git "$1"; }

in_production() { follows_git "$1" && ready "$1"; }

gone() { ! kubectl get namespace "$1" >/dev/null 2>&1; }

reading() { # the scenarios read this revision
  [[ $(kubectl get applicationset scenarios -n argocd -o jsonpath='{.spec.template.spec.source.targetRevision}') == "$1" ]]
}

named() { # the namespace of a scenario; nothing for none
  case ${1#boutique-} in
    none) ;;
    a | b | c | d | a0 | c-prime) echo "boutique-${1#boutique-}" ;;
    *) echo "$1 isn't a scenario: a, b, c, d, a0, c-prime or none" >&2 && return 1 ;;
  esac
}

start() {
  local revision=$1 production began=$SECONDS
  production=$(named "$2")
  sed -e "s|targetRevision: main\$|targetRevision: $revision|" \
    -e "/- name: production\$/{n;s|value: .*|value: \"$production\"|}" scenarios.yaml |
    kubectl apply -f -
  # If the session was open at another branch, Argo CD has to be told to read git again (fault 65).
  kubectl annotate application.argoproj.io scenarios -n argocd argocd.argoproj.io/refresh=hard --overwrite >/dev/null
  wait_for "the session" 900 ready scenarios
  wait_for "the scenarios at $revision" 300 reading "$revision"
  [[ -z $production ]] || wait_for "$production" 900 in_production "$production"
  echo "session open in $((SECONDS - began)) s, at $revision, production ${production:-none}"
}

production() {
  local new old index
  new=$(named "${1:?which scenario plays production, or none}")
  old=$(application scenarios '{.spec.source.helm.parameters[?(@.name=="production")].value}')
  if [[ $new == "$old" ]]; then
    echo "production is already ${new:-none}"
    return
  fi
  # Only that value, because in AKS the application has others.
  index=$(application scenarios '{range .spec.source.helm.parameters[*]}{.name}{"\n"}{end}' | grep -nx production | cut -d: -f1) ||
    { echo "the session has no parameter production: start it again" >&2 && exit 1; }
  kubectl patch application.argoproj.io scenarios -n argocd --type json \
    -p "[{\"op\": \"add\", \"path\": \"/spec/source/helm/parameters/$((index - 1))/value\", \"value\": \"$new\"}]" >/dev/null
  wait_for "the session" 300 ready scenarios
  if [[ -n $old ]]; then
    # The one before stops following git, and is taken down.
    wait_for "$old letting go of git" 300 let_go "$old"
    kubectl delete application.argoproj.io "$old" -n argocd --timeout=300s >/dev/null
    wait_for "$old taken down" 300 gone "$old"
    echo "$old: no longer production, and taken down"
  fi
  if [[ -n $new ]]; then
    wait_for "$new" 900 in_production "$new"
    echo "$new: production, and the public entrance goes to it"
  fi
}

stop() {
  # The scenarios apart, by their label: they outlive the application that holds them.
  kubectl delete application.argoproj.io scenarios -n argocd --ignore-not-found --timeout=600s
  kubectl delete application.argoproj.io -n argocd -l app.kubernetes.io/part-of=scenarios --timeout=600s
  # What Argo CD leaves on purpose: the namespaces and the kinds of each tool. And what istiod wrote by itself.
  kubectl delete namespace istio-system kyverno cert-manager entrance --ignore-not-found
  local crds
  mapfile -t crds < <(kubectl get crd -o name | grep -E '\.(istio\.io|kyverno\.io|wgpolicyk8s\.io|gateway\.networking\.k8s\.io|cert-manager\.io)$' || true)
  ((${#crds[@]} == 0)) || kubectl delete "${crds[@]}" >/dev/null
  kubectl delete configmap -A -l istio.io/config=true >/dev/null
  local left
  left=$(kubectl get namespace -o name | grep -E 'boutique-|istio-system|kyverno|cert-manager|entrance' || true)
  [[ -z $left ]] || { echo "still there: $left" >&2 && exit 1; }
}

case ${1:-} in
  start) start "${2:-main}" "${3:-none}" ;;
  production) production "${2:-}" ;;
  stop) stop ;;
  *) sed -n '2,10p' "$0" | sed 's/^# \{0,1\}//' && exit 2 ;;
esac
