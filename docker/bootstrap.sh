#!/bin/bash
# Adapted from Rattle's rattle/bootstrap.sh, https://github.com/anthropics/rattle
# Copyright 2026 Anthropic PBC, under the Apache License 2.0
# Changed so that it goes on from the last finished stage. Run it in
# the rattle-build image, with Rattle's source at /rattle:
#
#   docker run -d --name rattle-bootstrap --platform linux/amd64 -v rattle-src:/rattle \
#     -v rattle-cargo:/root/.cargo/registry -v rattle-rustup:/root/.rustup \
#     -v "$PWD/docker:/scripts:ro" rattle-build bash /scripts/bootstrap.sh
#
# The cargo and rustup volumes matter: stage 2 builds offline, from what stage 0 downloaded.
#
# The stages are those of /rattle/rattle/bootstrap.sh; keep them the same.
set -euo pipefail
cd /rattle/rattle
source bootstrap/steps.sh
mkdir -p build/stage{1..5} build/done
export ANTT_CACHE_DIR=$PWD/build/stage1/antt-cache

# Later stages build offline, so get antt's crates even if stage 0 ran in another container.
(cd ../antt && rustup target add x86_64-unknown-linux-musl && cargo fetch --locked)

stage() {
  if [ -e "build/done/$1" ]; then echo "$(date -u +%T) stage $1 was already done"; return; fi
  echo "$(date -u +%T) stage $1 starts"
  "stage$1"
  touch "build/done/$1"
  echo "$(date -u +%T) stage $1 is done"
}
stage0() { build_antt; generate_sources; bootstrap/mounts/generate.sh; }
stage1() { compile_with_antt build/stage1/bootstrap; }
stage2() {
  if [ ! -e build/done/compiled2 ]; then
    compile_with_prover build/stage1/bootstrap build/stage2
    touch build/done/compiled2
  fi
  build_image
  link build/stage1/bootstrap build/stage2 rattle --image $image
}
stage3() {
  optimize build/stage2/rattle build/stage3
  link build/stage2/rattle build/stage3 rattle --image $image
}
optimized() {
  optimize "build/stage$(($1 - 1))/rattle" "build/stage$1" -O3 --profile compiler/cli/rattle/profile.txt
  link "build/stage$(($1 - 1))/rattle" "build/stage$1" rattle --image $image
}
stage4() { optimized 4; }
stage5() { optimized 5; }

for number in 0 1 2 3 4 5; do stage $number; done
diff --recursive --brief build/stage4 build/stage5
install build/stage5/rattle build/rattle
sha256sum build/rattle
echo BOOTSTRAP-OK
