#!/bin/bash
# Runs bench/run.py on what bench/build.sh made. Leave the computer alone meanwhile.
set -euo pipefail
cd "$(dirname "$0")/.."
docker run --rm --network none --platform linux/amd64 -v "$PWD/bench:/bench:ro" -v "$PWD/target/bench:/programs" \
  blood-chess-bench python3 /bench/run.py /programs "$@"
