#!/bin/sh
# The analysis of a campaign in its image, which Docker builds again only if requirements.txt has changed. It reads
# the repository and writes next to measures.csv, as whoever runs it.
#
#   analysis/run.sh results/pilot/measures.csv        # in results/pilot/analysis/
#   analysis/run.sh check                             # the checks of the CI, all of them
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
# The folder of measures.csv where it is, so that the plan keeps its name.
exec docker run --rm --user "$(id -u):$(id -g)" --volume "$PWD:/repo:ro" --volume "$folder:$folder" \
  analysis python3 analysis/analysis.py "$folder/$(basename "$measures")"
