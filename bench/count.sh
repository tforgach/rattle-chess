#!/bin/bash
# Counts instructions with QEMU, for what bench/build.sh made. The first run builds QEMU.
set -euo pipefail
cd "$(dirname "$0")/.."
docker build -q -t blood-chess-count bench/count > /dev/null
docker run --rm --network none -v "$PWD/bench:/bench:ro" -v "$PWD/target/bench:/programs:ro" \
  blood-chess-count python3 /bench/count/run.py
