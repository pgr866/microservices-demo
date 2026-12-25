#!/bin/sh
# The analysis of a campaign, in its image.
#
#   analysis/run.sh results/pilot/measures.csv        # writes in results/pilot/analysis/
#   analysis/run.sh check                             # the checks of the CI
#   analysis/run.sh check known                       # or one
set -eu
cd "$(dirname "$0")/.."
docker build --quiet --tag analysis analysis > /dev/null
if [ "${1:-}" = check ]; then
  shift
  exec docker run --rm --user "$(id -u):$(id -g)" --volume "$PWD:/repo:ro" analysis python3 analysis/check.py "$@"
fi
measures=${1:?which measures.csv: results/<plan>/measures.csv}
folder=$(cd "$(dirname "$measures")" && pwd)
exec docker run --rm --user "$(id -u):$(id -g)" --volume "$PWD:/repo:ro" --volume "$folder:$folder" \
  analysis python3 analysis/analysis.py "$folder/$(basename "$measures")"
