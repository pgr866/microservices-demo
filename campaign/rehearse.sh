#!/usr/bin/env bash
# The rehearsal of the pipeline of the experiment, in a machine of GitHub (.github/workflows/experiment.yaml, cluster kind):
# kind inside it, and the plan round by round, as the jobs of AKS do it. Its numbers are worth nothing (ADR 0033).
#
#   campaign/rehearse.sh            # in the image of campaign/Dockerfile (target kind)
#
# From the environment: REVISION (the commit that Argo CD deploys), PLAN, SESSION (1) and WORK (a folder of its own).
set -euo pipefail
cd "$(dirname "$0")/.."
: "${REVISION:?the commit that Argo CD deploys}" "${PLAN:?the plan}" "${WORK:?a folder of its own}"
export SESSION=${SESSION:-1} KUBECONFIG=$WORK/kubeconfig
NAME=$(python3 -c 'import sys, tomllib; print(tomllib.load(open(sys.argv[1], "rb"))["name"])' "$PLAN")
began=$SECONDS
say() { printf '\n%s  %s\n' "$(date +%T)" "$*"; }

say "the cluster, with Argo CD and the tools at $REVISION: kind/up.sh"
kind/up.sh "$REVISION"
say "everything that the scenarios need, synced and healthy"
python3 - <<'EOF'
import sys
sys.path.insert(0, "argocd")
import scenario
if not scenario.poll(900, lambda: not scenario.missing_tools(), every=10):
    sys.exit("not after 15 min: " + "; ".join(scenario.missing_tools()))
EOF
say "up in $((SECONDS - began)) s"

# A job begins with an empty folder, and restores what was measured before.
job() {
  rm -rf "$WORK/results"
  python3 campaign/pipeline.py round --cluster kind --kubeconfig "$KUBECONFIG" --keep "$WORK/kept" --results "$WORK/results" \
    --summary "${SUMMARY:-/dev/null}" "$@" | tee "$WORK/job.txt"
}

say "a job: the first round"
job
say "a job with 12 min: it has to stop halfway, because of its time"
job --for 12m
grep -q "its time was up" "$WORK/job.txt" || { echo "it didn't stop because of its time: nothing was rehearsed of it" >&2 && exit 1; }
say "a job: what is left of the second round"
job
say "a job: nothing left to do, and measures.csv for the analysis"
job --output "${OUTPUT:-/dev/null}"
grep -q "nothing left to do" "$WORK/job.txt" || { echo "the last job found something left to do" >&2 && exit 1; }

say "the index, from the results of the last job: every run of the plan there and valid"
python3 campaign/campaign.py index "$PLAN" --out "$WORK/results/$NAME"
say "rehearsed in $(((SECONDS - began) / 60)) min"
