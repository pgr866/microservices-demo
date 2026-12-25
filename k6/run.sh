#!/usr/bin/env bash
# One run against one scenario, which has to be up (argocd/scenario.py up). README.md says what it does.
#
#   k6/run.sh <namespace of the scenario> <run> [role...]
#   k6/run.sh boutique-a a-1                                     # the load and the witness
#   FAULT=chaos/e2-pod-kill.yaml k6/run.sh boutique-a a-2        # and a fault, or a file of isolation/
#   k6/run.sh boutique-a cal-1 calibration
#
# From the environment: RATE (page loads a second, 20), WITNESS_RATE (purchases a second, 2), WARMUP (3m),
# DURATION (5m), OUT (results), FAULT and FAULT_AT (its moment in the measurement, 2m); and, for the
# calibration, RATES, STEP and STOP (calibrate.js). Exit code 1 if the run isn't valid.
set -euo pipefail

if [[ $# -lt 2 ]]; then
  sed -n '2,11p' "$0" | sed 's/^# \{0,1\}//'
  exit 2
fi
export TARGET=$1 RUN=$2
shift 2
FAULT=${FAULT:-} FAULT_AT=${FAULT_AT:-2m}
if [[ $# -gt 0 ]]; then
  ROLES=("$@")
elif [[ ${FAULT##*/} == *intruder* ]]; then # whether it gets in doesn't depend on the load
  ROLES=()
else
  ROLES=(load witness)
fi

LOAD_RATE=${RATE:-20} WITNESS_RATE=${WITNESS_RATE:-2}
export WARMUP=${WARMUP:-3m} DURATION=${DURATION:-5m} RATES=${RATES:-} STEP=${STEP:-} STOP=${STOP:-}
OUT=${OUT:-results}/$RUN
DIR=$(cd "$(dirname "$0")" && pwd)
SCENARIO=$DIR/../argocd/scenario.py

seconds() { # 1m30s -> 1*60+30+0 -> 90
  echo "$(($(sed 's/h/*3600+/; s/m/*60+/; s/s/+/' <<<"$1")0))"
}

# What each role runs, the same for every scenario. CPU is the most that it may use, and RESERVED what it is sure
# to have. The memory of the load is for its virtual users: enough up to ~180 page loads a second (fault 36).
role() {
  case $1 in
    load) SCRIPT=load.js RATE=$LOAD_RATE CPU=1 RESERVED=250m MEMORY=1Gi ;;
    witness) SCRIPT=witness.js RATE=$WITNESS_RATE CPU=250m RESERVED=100m MEMORY=256Mi ;;
    calibration) SCRIPT=calibrate.js RATE=$LOAD_RATE CPU=1 RESERVED=250m MEMORY=1Gi ;;
    *) echo "unknown role: $1" >&2 && exit 2 ;;
  esac
  export ROLE=$1 SCRIPT RATE CPU RESERVED MEMORY
}

# 1. Before the load. The scripts in the cluster are those of this checkout: Argo CD keeps them as git says, and
# would undo any other within 3 s without a word (fault 47).
for f in load.js witness.js calibrate.js lib/run.js lib/mix.js ../e2e/lib/shop.js; do
  [[ $f == */shop.js ]] && map=shop-lib || map=k6-scripts
  if ! kubectl get configmap "$map" -n k6 -o go-template="{{index .data \"${f##*/}\"}}" 2>/dev/null | cmp -s - "$DIR/$f"; then
    echo "${f##*/} in the cluster isn't the one of this checkout: push it and have Argo CD read this branch" \
      "(argocd/README.md#another-revision)" >&2
    exit 1
  fi
done
# No other run is going on: the Jobs of one that was killed go on without it, and their load would add up (fault 53).
others=$(kubectl get jobs -n k6 -o jsonpath='{.items[?(@.status.active)].metadata.name}')
if [[ -n $others ]]; then
  echo "another run is still going on: $others (kubectl delete job -n k6 -l app.kubernetes.io/part-of=k6)" >&2
  exit 1
fi
# The scenario is what git says.
python3 "$SCENARIO" check "$TARGET"
# The fault can do its work.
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

# 2. The load: a Job per role. If this is stopped halfway, they are deleted too.
trap 'kubectl delete job -n k6 -l "k6-run=$RUN" >/dev/null; exit 130' INT TERM

START=$(date -u +%FT%T.%3NZ)
SENT=""
for r in "${ROLES[@]}"; do
  role "$r"
  SENT="$SENT\"$ROLE\": $RATE, "
  kubectl delete job -n k6 "$ROLE-$RUN" --ignore-not-found --wait >/dev/null
  envsubst '$ROLE $RUN $TARGET $SCRIPT $RATE $WARMUP $DURATION $RATES $STEP $STOP $CPU $RESERVED $MEMORY' <"$DIR/job.yaml" |
    kubectl create -n k6 -f - >/dev/null
  if [[ $ROLE == calibration ]]; then
    echo "$ROLE: $SCRIPT against $TARGET, $WARMUP + steps of ${STEP:-2m} at ${RATES:-20,40...300} a second"
  else
    echo "$ROLE: $SCRIPT at $RATE a second against $TARGET, $WARMUP + $DURATION"
  fi
done
cat >"$OUT/run.json" <<END
{"run": "$RUN", "namespace": "$TARGET", "rates": {${SENT%, }}, "warmup": "$WARMUP", "duration": "$DURATION", "fault": "$FAULT", "start": "$START"}
END

# 3. The fault, meanwhile, counted from the start of the witness; without a load, now. Its script deletes what it
# created however it ends, also if this one is stopped.
if [[ -n $FAULT ]]; then
  moment=()
  if [[ ${#ROLES[@]} -gt 0 ]]; then
    moment=(--job "witness-$RUN" --after $(($(seconds "$WARMUP") + $(seconds "$FAULT_AT"))))
  fi
  python3 "$INJECTOR" run "$TARGET" "$FAULT" "$OUT" "${moment[@]}" &
  INJECT=$!
  trap 'kill "$INJECT" 2>/dev/null && wait "$INJECT"' EXIT
fi

# 4. The end of each Job, Complete or Failed: either way its log is what the run measured.
length=$(($(seconds "$WARMUP") + $(seconds "$DURATION")))
if [[ " ${ROLES[*]} " == *" calibration "* ]]; then # every step, at most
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
  # How it ended: a k6 killed for lack of memory leaves no word in its log.
  kubectl get pod -n k6 -l "job-name=$r-$RUN" \
    -o jsonpath='{.items[0].status.containerStatuses[?(@.name=="k6")].state.terminated}' >"$OUT/$r.state"
done
ended() { sed -i "s/}\$/, \"end\": \"$(date -u +%FT%T.%3NZ)\"}/" "$OUT/run.json"; }

# 5. What it measured, what the fault cost, and whether the scenario is still what git says.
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
    *intruder*) ;; # e3.py has said whether it got in
    *neighbor*) python3 "$DIR/slowdown.py" "$OUT" ;;
    *) python3 "$DIR/mttr.py" "$OUT" ;;
  esac
fi
[[ ${#ROLES[@]} -gt 0 ]] || ended
python3 "$SCENARIO" check "$TARGET" --since "$START" --out "$OUT/scenario.json" || valid=1
exit "$valid"
