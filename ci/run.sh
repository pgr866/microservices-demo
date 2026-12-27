#!/bin/sh
# What the CI checks of the platform, in the image of its tools. What they download is kept in ci-cache/.
#
#   ci/run.sh                       # all of it
#   ci/run.sh check                 # the manifests, Terraform, the scripts and the workflows (check.sh)
#   ci/run.sh simulate [name]       # the scripts of Azure against what isn't there, and what fits in AKS (simulate.py)
set -eu
cd "$(dirname "$0")/.."
docker build --quiet --target platform --tag ci ci > /dev/null
mkdir -p ci-cache
tools() {
  docker run --rm --user "$(id -u):$(id -g)" --env GITHUB_ACTIONS --env CACHE=/cache --volume "$PWD:/repo:ro" \
    --volume "$PWD/ci-cache:/cache" ci "$@"
}
case ${1:-all} in
  check) tools ci/check.sh ;;
  simulate) shift && tools python3 ci/simulate.py "$@" ;;
  all) tools ci/check.sh && tools python3 ci/simulate.py ;;
  *) echo "usage: ci/run.sh [check | simulate [name]]" >&2 && exit 2 ;;
esac
