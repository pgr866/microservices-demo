#!/usr/bin/env bash
# One run against one scenario: a Job of k6 per role (by default the load and the witness), all
# started together in the namespace k6; waits for them, keeps the log of each pod and splits it into
# the summary and the witness's page loads (collect.py), in results/<run>/. See README.md.
#
#   k6/run.sh <namespace of the scenario> <run> [role...]
#
# Roles: load, witness, calibration, fixed-vus (a lab: the load with fixed users, fault 35).
# From the environment: RATE (page loads a second of the load, 20), WITNESS_RATE (purchases a
# second of the witness, 2), WARMUP (1m), DURATION (5m), OUT (results). Only for the lab of fault
# 36, MAX_VUS (the ceiling of VUs) and CPU (of k6). For the calibration, RATES, STEP and STOP
# (calibrate.js). From the root of the repo, with kubectl on the cluster.
set -euo pipefail

if [[ $# -lt 2 ]]; then
  sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//'
  exit 2
fi
export TARGET=$1 RUN=$2
shift 2
if [[ $# -gt 0 ]]; then ROLES=("$@"); else ROLES=(load witness); fi

LOAD_RATE=${RATE:-20} WITNESS_RATE=${WITNESS_RATE:-2} K6_CPU=${CPU:-}
export WARMUP=${WARMUP:-1m} DURATION=${DURATION:-5m} MAX_VUS=${MAX_VUS:-} RATES=${RATES:-} STEP=${STEP:-} STOP=${STOP:-}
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
# 50 page loads a second the load used 0.06 CPU and ~0.7 MiB per VU created up front (lib/run.js):
# 1 GiB holds the VUs of a stall up to ~200 page loads a second (fault 36).
role() {
  case $1 in
    load) SCRIPT=load.js RATE=$LOAD_RATE CPU=1 MEMORY=1Gi ;;
    witness) SCRIPT=witness.js RATE=$WITNESS_RATE CPU=250m MEMORY=256Mi ;;
    calibration) SCRIPT=calibrate.js RATE=$LOAD_RATE CPU=1 MEMORY=1Gi ;;
    fixed-vus) SCRIPT=lab/fixed-vus.js RATE=$LOAD_RATE CPU=1 MEMORY=1Gi ;;
    *) echo "unknown role: $1" >&2 && exit 2 ;;
  esac
  CPU=${K6_CPU:-$CPU}
  export ROLE=$1 SCRIPT RATE CPU MEMORY
}

kubectl get namespace "$TARGET" >/dev/null
# The namespace, the NetworkPolicy and the scripts of this commit; nothing changes if they are there.
kubectl apply -k "$DIR" >/dev/null
mkdir -p "$OUT"

START=$(date -u +%FT%T.%3NZ)
SENT=""
for r in "${ROLES[@]}"; do
  role "$r"
  SENT="$SENT\"$ROLE\": $RATE, "
  kubectl delete job -n k6 "$ROLE-$RUN" --ignore-not-found --wait >/dev/null
  envsubst '$ROLE $RUN $TARGET $SCRIPT $RATE $WARMUP $DURATION $MAX_VUS $RATES $STEP $STOP $CPU $MEMORY' <"$DIR/job.yaml" |
    kubectl create -n k6 -f - >/dev/null
  if [[ $ROLE == calibration ]]; then
    echo "$ROLE: $SCRIPT against $TARGET, steps of ${STEP:-2m} at ${RATES:-20,40...300} a second"
  else
    echo "$ROLE: $SCRIPT at $RATE a second against $TARGET, $WARMUP + $DURATION"
  fi
done
cat >"$OUT/run.json" <<EOF
{"run": "$RUN", "namespace": "$TARGET", "rates": {${SENT%, }}, "warmup": "$WARMUP", "duration": "$DURATION", "start": "$START"}
EOF

# Every Job ends Complete or, if k6 exits with an error (a threshold that aborts the run), Failed:
# either way its log is what the run measured.
length=$(($(seconds "$WARMUP") + $(seconds "$DURATION")))
if [[ " ${ROLES[*]} " == *" calibration "* ]]; then # every step, at most (calibrate.js)
  steps=$(tr ',' '\n' <<<"${RATES:-20,40,60,80,100,120,140,160,180,200,220,240,260,280,300}" | wc -l)
  length=$((steps * $(seconds "${STEP:-2m}")))
fi
deadline=$(($(date +%s) + length + 300))
for r in "${ROLES[@]}"; do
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
sed -i "s/}\$/, \"end\": \"$(date -u +%FT%T.%3NZ)\"}/" "$OUT/run.json"

python3 "$DIR/collect.py" "$OUT"
kubectl delete job -n k6 -l "k6-run=$RUN" >/dev/null
