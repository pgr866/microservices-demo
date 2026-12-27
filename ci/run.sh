#!/bin/sh
# Runs check.sh in the image of its tools (Dockerfile), here or in the CI. What they download is kept in ci-cache/.
set -eu
cd "$(dirname "$0")/.."
docker build --quiet --target platform --tag ci ci > /dev/null
mkdir -p ci-cache
docker run --rm --user "$(id -u):$(id -g)" --env CACHE=/cache --volume "$PWD:/repo:ro" --volume "$PWD/ci-cache:/cache" ci ci/check.sh
