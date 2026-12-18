#!/usr/bin/env bash
# The rehearsal of the pipeline of the experiment, in a machine of GitHub (.github/workflows/experiment.yaml, cluster kind):
# kind inside it, with the tools and a session at this commit, as on the computer of the author; then the plan, round by
# round, as the jobs of AKS do it: each one with an empty results folder and what was measured before restored from where it
# is kept, and one of them with too little time, so that it stops halfway and the next one goes on. Its numbers aren't worth
# anything: what it says is that everything fits together (ADR 0033).
#
#   campaign/rehearse.sh            # in the image of campaign/Dockerfile (target kind)
#
# From the environment: REVISION (the commit that Argo CD deploys: this one), PLAN (a plan without [machine]), SESSION (1)
# and WORK, a folder of its own for the kubeconfig, the results and what is kept between rounds. It needs the Docker of the
# machine (its socket) and its network (the API server of kind is at 127.0.0.1). Exit code 1 if anything of it didn't happen
# as it has to, or a run of the plan is missing at the end.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${REVISION:?the commit that Argo CD deploys}" "${PLAN:?the plan}" "${WORK:?a folder of its own}"
export SESSION=${SESSION:-1} KUBECONFIG=$WORK/kubeconfig
NAME=$(python3 -c 'import sys, tomllib; print(tomllib.load(open(sys.argv[1], "rb"))["name"])' "$PLAN")
began=$SECONDS
say() { printf '\n%s  %s\n' "$(date +%T)" "$*"; }

say "the cluster: kind/up.sh"
kind/up.sh
say "Argo CD, and the tools at $REVISION"
helm install argocd argo-cd --repo https://argoproj.github.io/argo-helm --version 10.20.4 -n argocd --create-namespace \
  -f kind/argocd-values.yaml --wait --timeout 15m
kubectl apply -f argocd/projects.yaml
sed "s|targetRevision: main\$|targetRevision: $REVISION|" argocd/tools.yaml | kubectl apply -f -
say "a session at $REVISION"
argocd/session.sh start "$REVISION"
say "everything that the scenarios need, synced and healthy"
python3 - <<'EOF'
import sys
sys.path.insert(0, "argocd")
import scenario
if not scenario.poll(900, lambda: not scenario.missing_tools(), every=10):
    sys.exit("not after 15 min: " + "; ".join(scenario.missing_tools()))
EOF
say "up in $((SECONDS - began)) s"

# One job: nothing in its results folder, and what was measured before, from where it is kept.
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
