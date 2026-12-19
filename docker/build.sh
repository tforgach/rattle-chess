#!/bin/bash
# Builds the engine with every proof checked, into the volume rattle-out for docker/run.sh.
# If any proof fails, it stops and leaves the last engine as it was.
set -euo pipefail
cd "$(dirname "$0")/.."
docker/prove.sh build //chess/verified/... //chess/engine
docker exec rattle-dev cat /rattle/rattle/bazel-bin/chess/engine/engine |
  docker run -i --rm --platform linux/amd64 -v rattle-out:/out rattle-build \
    bash -c 'cat > /out/engine.new && chmod +x /out/engine.new && mv /out/engine.new /out/engine'
echo "The verified engine is ready: docker/run.sh"
