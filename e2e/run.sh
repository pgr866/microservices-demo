#!/bin/sh
# Builds the production images, starts the shop and runs the end-to-end tests. BUILD=0 takes the images
# already built, without touching them. Removes everything at the end unless KEEP=1.
#
# In logs/: how each test ended (tests), the images that ran (images) and, if something failed, the log
# of each service, which would go with the containers.
set -eu
cd "$(dirname "$0")"

rm -rf logs
mkdir logs

cleanup() {
  status=$?
  docker compose ps --all --quiet | xargs docker inspect \
    --format '{{index .Config.Labels "com.docker.compose.service"}} {{.Config.Image}} {{.Image}}' >logs/images || true
  if [ "$status" != 0 ]; then
    for service in $(docker compose --profile test config --services); do
      docker compose --profile test logs --no-color --no-log-prefix --timestamps "$service" >"logs/$service.log" 2>&1 || true
    done
    echo "It failed. The log of each service is in e2e/logs/" >&2
  fi
  docker compose unpause paymentservice 2>/dev/null || true
  docker compose start redis-cart 2>/dev/null || true
  if [ "${KEEP:-0}" != 1 ]; then
    docker compose --profile test down --volumes --remove-orphans
  fi
}
trap cleanup EXIT

# run <script> [--no-deps]
run() {
  script=$1
  shift
  echo "== $script"
  if ! docker compose run --rm "$@" k6 run "$script"; then
    echo "$script failed" >>logs/tests
    exit 1
  fi
  echo "$script passed" >>logs/tests
}

if [ "${BUILD:-1}" = 0 ]; then
  docker compose up --detach --no-build
else
  docker compose up --detach --build
fi
run smoke.js
run cart-concurrent.js --no-deps
run load.js --no-deps

# --no-deps from here: `ready` would wait for the service taken down.
docker compose pause paymentservice
run payment-hung.js --no-deps
docker compose unpause paymentservice

docker compose stop redis-cart
run redis-down.js --no-deps
