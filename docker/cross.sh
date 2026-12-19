#!/bin/bash
# Runs the proved move list beside the plain engine's, and compares them.
set -euo pipefail
cd "$(dirname "$0")/.."
docker run --rm --platform linux/amd64 -v rattle-src:/rattle:ro -v "$PWD:/chess:ro" -v rattle-out:/out rattle-build bash -c '
  cd /rattle/rattle; V=/chess/verified
  build/rattle build --unproved --crate-name cross --output /out/cross --library-crates core,os,access,heap,global,alloc,std \
    core=library/core/src/lib.rt os=library/os/src/lib.rt,core access=library/access/src/lib.rt,core,os \
    heap=library/heap/src/lib.rt,core,access,os global=library/global/src/lib.rt,core alloc=library/alloc/src/lib.rt,core,global \
    std=library/std/src/lib.rt,core,access,alloc,global,heap,os \
    shapes=$V/shapes/src/lib.rt,core board=$V/board/src/lib.rt,core,shapes moves=$V/moves/src/lib.rt,core,shapes,board \
    generate=$V/generate/src/lib.rt,core,alloc,std,shapes,board,moves rules=/chess/rules/src/lib.rs,core,alloc,std \
    cross=$V/cross/main.rs,core,alloc,std,shapes,board,moves,generate,rules
  while read -r line; do echo "$line" | timeout 100 /out/cross & done <<END
2 rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1
2 r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1
2 8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1
2 r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1
2 rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ - 1 8
2 r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 1
END
  wait'
