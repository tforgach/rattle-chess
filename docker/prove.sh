#!/bin/bash
# Runs Bazel on the verified crates, in a container that stays up so that the
# next run is fast. The project appears in Rattle's source as the folder chess.
#
#   docker/prove.sh run //chess/verified/shapes:shapes.dev     # open goals, while working
#   docker/prove.sh build //chess/verified/...                 # the verdict
set -euo pipefail
cd "$(dirname "$0")/.."
if [ -z "$(docker ps -q --filter name=^rattle-dev$)" ]; then
  docker rm -f rattle-dev > /dev/null 2>&1 || true
  docker run --rm --platform linux/amd64 -v rattle-src:/rattle rattle-build mkdir -p /rattle/rattle/chess/{spec,verified,rules,engine}
  docker run -d --name rattle-dev --init --platform linux/amd64 -v rattle-src:/rattle -v rattle-bazel:/root/.cache \
    -v rattle-cargo:/root/.cargo/registry -v rattle-rustup:/root/.rustup \
    -v "$PWD/spec:/rattle/rattle/chess/spec" -v "$PWD/verified:/rattle/rattle/chess/verified" \
    -v "$PWD/rules:/rattle/rattle/chess/rules" -v "$PWD/engine:/rattle/rattle/chess/engine" \
    rattle-build sleep infinity > /dev/null
fi
docker exec -w /rattle/rattle rattle-dev bazel "$1" --curses=no --show_progress_rate_limit=20 --noshow_loading_progress "${@:2}"
