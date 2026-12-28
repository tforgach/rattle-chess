#!/bin/bash
# Builds the engine and the lister with Rattle, Blood and rustc, for x86-64-v3 Linux, into
# target/bench. The verified engine is the one that docker/build.sh made earlier.
#
# It needs both compilers: see bench/README.md.
set -euo pipefail
cd "$(dirname "$0")/.."
docker build -q --platform linux/amd64 -t blood-chess-bench bench > /dev/null
mkdir -p target/bench target/erased
for crate in shapes board moves generate; do
  python3 bench/erase.py verified/$crate/src/lib.rt > target/erased/$crate.rs
done
box=(docker run --rm --platform linux/amd64 -v "$PWD:/chess:ro" -v "$PWD/target/bench:/out" -v rattle-src:/rattle:ro
  -v rattle-out:/verified:ro -v "$PWD/toolchain/blood-linux:/blood" -v blood-cache:/root/.cache blood-chess-bench bash -euc)

"${box[@]}" '
  cp /verified/engine /out/engine-rattle-verified
  cd /rattle/rattle; V=/chess/verified
  library="core=library/core/src/lib.rt os=library/os/src/lib.rt,core access=library/access/src/lib.rt,core,os
    heap=library/heap/src/lib.rt,core,access,os global=library/global/src/lib.rt,core alloc=library/alloc/src/lib.rt,core,global
    std=library/std/src/lib.rt,core,access,alloc,global,heap,os"
  chess="rules=/chess/rules/src/lib.rs,core,alloc,std shapes=$V/shapes/src/lib.rt,core board=$V/board/src/lib.rt,core,shapes
    moves=$V/moves/src/lib.rt,core,shapes,board generate=$V/generate/src/lib.rt,core,alloc,std,shapes,board,moves"
  rattle() { build/rattle build --unproved -O3 --library-crates core,os,access,heap,global,alloc,std "$@"; }
  for suffix in "" -whole; do
    whole=${suffix:+--whole-program}
    ( time rattle $whole --feature engine/proved --crate-name engine --output /out/engine-rattle$suffix $library $chess \
      referee=$V/referee/src/lib.rt,core,alloc,std,shapes,board,moves,generate \
      engine=/chess/engine/src/main.rs,core,alloc,std,rules,shapes,board,moves,generate,referee ) 2>&1 | sed "s/^/rattle$suffix engine: /"
    rattle $whole --crate-name lister --output /out/lister-rattle$suffix $library $chess \
      lister=/chess/bench/lister.rs,core,alloc,std,shapes,board,moves,generate,rules
  done' &

"${box[@]}" '
  cp -r /chess/blood /tmp/blood && cd /tmp/blood
  for program in engine:chess.main lister:lister.main; do
    out=/out/${program%:*}-blood entry=${program#*:}
    ( time /blood/bin/blood build $entry -o $out ) 2>&1 | sed "s/^/blood ${program%:*}: /"
    /blood/bin/blood build $entry --opt 3 --lto full -o $out-tuned
  done' &

"${box[@]}" '
  export CARGO_TARGET_DIR=/tmp/target
  cd /tmp && cp -r /chess/{Cargo.toml,Cargo.lock,rules,engine} . 
  flags="--edition 2024 -C target-cpu=x86-64-v3 -C overflow-checks=on"
  build() { # build NAME CARGO_FLAGS RUSTC_FLAGS
    ( time env RUSTFLAGS="-C target-cpu=x86-64-v3" cargo build --offline -q --release $2 ) 2>&1 | sed "s/^/$1 engine: /"
    cp /tmp/target/release/engine /out/engine-$1
    mkdir -p /tmp/$1 && cd /tmp/$1
    for crate in rules:/chess/rules/src/lib.rs shapes board moves generate; do
      name=${crate%:*} source=${crate#*:}; [ $source = $name ] && source=/chess/target/erased/$name.rs
      rustc $flags $3 -A warnings --crate-type rlib --crate-name $name -L . $(extern) $source; built="$built $name"
    done
    rustc $flags $3 --crate-name lister -L . $(extern) -o /out/lister-$1 /chess/bench/lister.rs; built=; cd /tmp
  }
  built=; extern() { for it in $built; do echo --extern $it=lib$it.rlib; done; }
  build rust "" "-C opt-level=3"
  build rust-tuned "--config profile.release.lto=\"fat\" --config profile.release.codegen-units=1" "-C opt-level=3 -C codegen-units=1 -C lto=fat"' &
status=0
for job in $(jobs -p); do wait "$job" || status=1; done
ls -l target/bench
exit $status
