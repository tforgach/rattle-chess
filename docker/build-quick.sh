#!/bin/bash
# Compiles the engine in two seconds but checks no proof, so nothing is guaranteed of
# the result. Use docker/build.sh for the engine to play. It goes to the volume rattle-quick.
# ENGINE_SOURCE is another folder for the engine's own source, to test a broken one.
set -euo pipefail
cd "$(dirname "$0")/.."
docker run --rm --platform linux/amd64 -v rattle-src:/rattle:ro -v "$PWD:/chess:ro" \
  -v "${ENGINE_SOURCE:-$PWD/engine/src}:/engine:ro" -v "${OUT:-rattle-quick}:/out" rattle-build bash -c '
  cd /rattle/rattle
  V=/chess/verified
  build/rattle build --unproved --feature engine/proved --crate-name engine --output /out/engine \
    --library-crates core,os,access,heap,global,alloc,std \
    core=library/core/src/lib.rt \
    os=library/os/src/lib.rt,core \
    access=library/access/src/lib.rt,core,os \
    heap=library/heap/src/lib.rt,core,access,os \
    global=library/global/src/lib.rt,core \
    alloc=library/alloc/src/lib.rt,core,global \
    std=library/std/src/lib.rt,core,access,alloc,global,heap,os \
    rules=/chess/rules/src/lib.rs,core,alloc,std \
    shapes=$V/shapes/src/lib.rt,core \
    board=$V/board/src/lib.rt,core,shapes \
    moves=$V/moves/src/lib.rt,core,shapes,board \
    generate=$V/generate/src/lib.rt,core,alloc,std,shapes,board,moves \
    referee=$V/referee/src/lib.rt,core,alloc,std,shapes,board,moves,generate \
    engine=/engine/main.rs,core,alloc,std,rules,shapes,board,moves,generate,referee'
