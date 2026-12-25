#!/bin/sh
# The checks of checks.py, in the image of its tools. What they download is kept in ci-cache/.
#
#   ci/run.sh                  # every check
#   ci/run.sh linter plans     # only these
set -eu
cd "$(dirname "$0")/.."
docker build --quiet --target platform --tag ci ci > /dev/null
mkdir -p ci-cache
summary=${GITHUB_STEP_SUMMARY:-}
exec docker run --rm --user "$(id -u):$(id -g)" --env GITHUB_ACTIONS --volume "$PWD:/repo:ro" --volume "$PWD/ci-cache:/cache" \
  ${summary:+--volume "$summary:/summary"} ci ${summary:+--summary /summary} "$@"
