#!/bin/sh
# The analysis of a campaign, in its image.
#
#   analysis/run.sh results/pilot/measures.csv        # writes in results/pilot/analysis/
#   analysis/run.sh check                             # for the CI: the campaigns of data/ still give the report they have there
set -eu
cd "$(dirname "$0")/.."
docker build --quiet --tag analysis analysis > /dev/null
analyse() {
  docker run --rm --user "$(id -u):$(id -g)" --volume "$PWD:/repo:ro" --volume "$1:$1" analysis python3 analysis/analysis.py "$1/measures.csv"
}
if [ "${1:-}" = check ]; then
  work=$(mktemp -d)
  trap 'rm -r "$work"' EXIT
  for known in pilot made-up; do
    mkdir "$work/$known"
    cp "analysis/data/$known/measures.csv" "$work/$known/"
    analyse "$work/$known" > /dev/null
    diff -u "analysis/data/$known/report.md" "$work/$known/analysis/report.md"
    echo "$known: the same report"
  done
  exit
fi
measures=${1:?which measures.csv: results/<plan>/measures.csv}
analyse "$(cd "$(dirname "$measures")" && pwd)"
