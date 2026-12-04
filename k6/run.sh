#!/usr/bin/env bash
# One run against one scenario: a Job of k6 per role (by default the load and the witness), all
# started together in the namespace k6, and, with FAULT, what is done to the scenario meanwhile, at its
# moment: an experiment of Chaos Mesh (chaos/inject.py), or the intruder or the noisy neighbor of E3
# (isolation/e3.py). Waits for them, keeps the log of each pod and splits it into the summary and the
# witness's page loads (collect.py), and says what the fault cost (mttr.py, slowdown.py), in
# results/<run>/. A scenario that Argo CD deployed has to be what git says before and after
# (argocd/scenario.py). See README.md.
#
#   k6/run.sh <namespace of the scenario> <run> [role...]
#   FAULT=chaos/e2-pod-kill.yaml k6/run.sh boutique-a a-1
#   FAULT=isolation/e3-neighbor.yaml k6/run.sh boutique-a a-2
#   FAULT=isolation/e3-intruder.yaml k6/run.sh boutique-a a-3      # no load, unless roles are given: ~80 s
#
# Roles: load, witness, calibration, fixed-vus (a lab: the load with fixed users, fault 35).
# From the environment: RATE (page loads a second of the load, 20), WITNESS_RATE (purchases a
# second of the witness, 2), WARMUP (3m), DURATION (5m), OUT (results), FAULT (a file of chaos/ or
# isolation/; none) and FAULT_AT (its moment in the measurement, 2m). Only for the lab of fault 36,
# MAX_VUS (the ceiling of VUs) and CPU (of k6). For the load in steps (calibration), RATES, STEP and
# STOP (calibrate.js). From the root of the repo, with kubectl on the cluster. Exit code 1 if the fault
# wasn't the one asked for, or the scenario isn't what git says: the run is not valid.
set -euo pipefail

if [[ $# -lt 2 ]]; then
  sed -n '2,21p' "$0" | sed 's/^# \{0,1\}//'
  exit 2
fi
export TARGET=$1 RUN=$2
shift 2
FAULT=${FAULT:-} FAULT_AT=${FAULT_AT:-2m}
if [[ $# -gt 0 ]]; then
  ROLES=("$@")
elif [[ ${FAULT##*/} == *intruder* ]]; then # in or out: the load changes nothing of it
  ROLES=()
else
  ROLES=(load witness)
fi

LOAD_RATE=${RATE:-20} WITNESS_RATE=${WITNESS_RATE:-2} K6_CPU=${CPU:-}
export WARMUP=${WARMUP:-3m} DURATION=${DURATION:-5m} MAX_VUS=${MAX_VUS:-} RATES=${RATES:-} STEP=${STEP:-} STOP=${STOP:-}
OUT=${OUT:-results}/$RUN
DIR=$(cd "$(dirname "$0")" && pwd)

seconds() { # 1m30s -> 90
  local text=$1 total=0
  while [[ $text =~ ^([0-9]+)(h|m|s)(.*)$ ]]; do
    case ${BASH_REMATCH[2]} in h) total=$((total + BASH_REMATCH[1] * 3600)) ;; m) total=$((total + BASH_REMATCH[1] * 60)) ;; s) total=$((total + BASH_REMATCH[1])) ;; esac
    text=${BASH_REMATCH[3]}
  done
  echo "$total"
}

# What each role runs, at which rate, with which resources: fixed, the same for every scenario. At
# 50 page loads a second the load used 0.06 CPU, at 220, 0.19, and ~0.7 MiB per VU created up front
# (lib/run.js): 1 GiB holds the VUs of a stall up to ~180 page loads a second (fault 36). CPU is the most it may
# use, and RESERVED what it is sure to have.
role() {
  case $1 in
    load) SCRIPT=load.js RATE=$LOAD_RATE CPU=1 RESERVED=250m MEMORY=1Gi ;;
    witness) SCRIPT=witness.js RATE=$WITNESS_RATE CPU=250m RESERVED=100m MEMORY=256Mi ;;
    calibration) SCRIPT=calibrate.js RATE=$LOAD_RATE CPU=1 RESERVED=250m MEMORY=1Gi ;;
    fixed-vus) SCRIPT=lab/fixed-vus.js RATE=$LOAD_RATE CPU=1 RESERVED=250m MEMORY=1Gi ;;
    *) echo "unknown role: $1" >&2 && exit 2 ;;
  esac
  [[ -z $K6_CPU ]] || CPU=$K6_CPU RESERVED=$K6_CPU
  export ROLE=$1 SCRIPT RATE CPU RESERVED MEMORY
}

kubectl get namespace "$TARGET" >/dev/null
# The scripts are those of this checkout, or the run doesn't start. They aren't applied from here: Argo CD
# keeps them as git says (argocd/tools), and would undo it within 3 s, before or after k6 read them, without
# a word (fault 47).
for f in load.js witness.js calibrate.js lib/run.js lib/mix.js lab/fixed-vus.js ../e2e/lib/shop.js; do
  [[ $f == */shop.js ]] && map=shop-lib || map=k6-scripts
  if ! kubectl get configmap "$map" -n k6 -o go-template="{{index .data \"${f##*/}\"}}" 2>/dev/null | cmp -s - "$DIR/$f"; then
    echo "${f##*/} in the cluster isn't the one of this checkout: push it and have Argo CD read this branch" \
      "(argocd/README.md#another-revision) or, without Argo CD, kubectl apply -k k6" >&2
    exit 1
  fi
done
# Alone: the Jobs of a run that was killed go on without it, and their load would be measured with this one's
# (fault 53).
others=$(kubectl get jobs -n k6 -o jsonpath='{.items[?(@.status.active)].metadata.name}')
if [[ -n $others ]]; then
  echo "another run is still going on: $others (kubectl delete job -n k6 -l app.kubernetes.io/part-of=k6)" >&2
  exit 1
fi
# Deployed by Argo CD (argocd/scenario.py up), and not by hand: it has to be what git says, untouched.
SCENARIO="$DIR/../argocd/scenario.py"
if kubectl get application.argoproj.io "$TARGET" -n argocd >/dev/null 2>&1; then
  python3 "$SCENARIO" check "$TARGET"
else
  SCENARIO=""
fi
# What can be wrong with the fault and is already known, before the load spends minutes on it.
if [[ -n $FAULT ]]; then
  if [[ ${#ROLES[@]} -gt 0 && " ${ROLES[*]} " != *" witness "* ]]; then
    echo "a fault is measured with the witness" >&2
    exit 2
  fi
  case ${FAULT##*/} in
    *intruder* | *neighbor*) INJECTOR=$DIR/../isolation/e3.py ;;
    *) INJECTOR=$DIR/../chaos/inject.py ;;
  esac
  python3 "$INJECTOR" check "$TARGET" "$FAULT"
fi
mkdir -p "$OUT"
rm -f "$OUT"/fault*.json "$OUT/mttr.json" "$OUT/slowdown.json" "$OUT/scenario.json"

# Stopped halfway, by hand or by the pipeline: the load stops too. The fault, below.
trap 'kubectl delete job -n k6 -l "k6-run=$RUN" >/dev/null; exit 130' INT TERM

START=$(date -u +%FT%T.%3NZ)
SENT=""
for r in "${ROLES[@]}"; do
  role "$r"
  SENT="$SENT\"$ROLE\": $RATE, "
  kubectl delete job -n k6 "$ROLE-$RUN" --ignore-not-found --wait >/dev/null
  envsubst '$ROLE $RUN $TARGET $SCRIPT $RATE $WARMUP $DURATION $MAX_VUS $RATES $STEP $STOP $CPU $RESERVED $MEMORY' <"$DIR/job.yaml" |
    kubectl create -n k6 -f - >/dev/null
  if [[ $ROLE == calibration ]]; then
    echo "$ROLE: $SCRIPT against $TARGET, $WARMUP + steps of ${STEP:-2m} at ${RATES:-20,40...300} a second"
  else
    echo "$ROLE: $SCRIPT at $RATE a second against $TARGET, $WARMUP + $DURATION"
  fi
done
cat >"$OUT/run.json" <<EOF
{"run": "$RUN", "namespace": "$TARGET", "rates": {${SENT%, }}, "warmup": "$WARMUP", "duration": "$DURATION", "fault": "$FAULT", "start": "$START"}
EOF

# The fault, meanwhile, counted from the start of k6 in the pod of the witness; without a load, now. Its
# script deletes what it created however it ends, also if this one is stopped.
if [[ -n $FAULT ]]; then
  moment=()
  if [[ ${#ROLES[@]} -gt 0 ]]; then
    moment=(--job "witness-$RUN" --after $(($(seconds "$WARMUP") + $(seconds "$FAULT_AT"))))
  fi
  python3 "$INJECTOR" run "$TARGET" "$FAULT" "$OUT" "${moment[@]}" &
  INJECT=$!
  trap 'kill "$INJECT" 2>/dev/null && wait "$INJECT"' EXIT
fi

# Every Job ends Complete or, if k6 exits with an error (a threshold that aborts the run), Failed:
# either way its log is what the run measured.
length=$(($(seconds "$WARMUP") + $(seconds "$DURATION")))
if [[ " ${ROLES[*]} " == *" calibration "* ]]; then # every step, at most (calibrate.js)
  steps=$(tr ',' '\n' <<<"${RATES:-20,40,60,80,100,120,140,160,180,200,220,240,260,280,300}" | wc -l)
  length=$(($(seconds "$WARMUP") + steps * $(seconds "${STEP:-2m}")))
fi
deadline=$(($(date +%s) + length + 300))
for r in "${ROLES[@]}"; do
  # shellcheck disable=SC2337 # kubectl writes one line and ends: grep can't leave it halfway
  until kubectl get job -n k6 "$r-$RUN" -o jsonpath='{.status.conditions[*].type}' | grep -qE 'Complete|Failed'; do
    if (($(date +%s) > deadline)); then
      echo "$r-$RUN still running after the time of the run" >&2
      exit 1
    fi
    sleep 5
  done
  kubectl logs -n k6 "job/$r-$RUN" -c k6 >"$OUT/$r.log"
  # How the container of k6 ended: a k6 killed for lack of memory leaves no word in its log.
  kubectl get pod -n k6 -l "job-name=$r-$RUN" \
    -o jsonpath='{.items[0].status.containerStatuses[?(@.name=="k6")].state.terminated}' >"$OUT/$r.state"
done
ended() { sed -i "s/}\$/, \"end\": \"$(date -u +%FT%T.%3NZ)\"}/" "$OUT/run.json"; }

valid=0
if [[ ${#ROLES[@]} -gt 0 ]]; then
  ended
  python3 "$DIR/collect.py" "$OUT"
  kubectl delete job -n k6 -l "k6-run=$RUN" >/dev/null
fi
if [[ -n $FAULT ]]; then
  wait "$INJECT" || valid=$?
  trap - EXIT
  case ${FAULT##*/} in
    *intruder*) ;; # whether it got in is all there is to say, and e3.py has said it
    *neighbor*) python3 "$DIR/slowdown.py" "$OUT" ;;
    *) python3 "$DIR/mttr.py" "$OUT" ;;
  esac
fi
[[ ${#ROLES[@]} -gt 0 ]] || ended
# Still what git says, with nothing synced meanwhile: the commit that was measured goes with the results.
if [[ -n $SCENARIO ]]; then
  python3 "$SCENARIO" check "$TARGET" --since "$START" --out "$OUT/scenario.json" || valid=1
fi
exit "$valid"
