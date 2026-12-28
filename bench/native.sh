#!/bin/bash
# Builds the engine and the lister for this computer with Blood and Rust, and times them.
# Rattle can only build for x86-64 Linux. BLOOD is Blood's compiler.
set -euo pipefail
cd "$(dirname "$0")/.."
blood=${BLOOD:-$PWD/toolchain/blood-mac/bin/blood} out=$PWD/target/native
mkdir -p "$out" target/erased
for program in engine:chess.main lister:lister.main; do
  (cd blood && "$blood" build ${program#*:} -o "$out/${program%:*}-blood" &&
    "$blood" build ${program#*:} --opt 3 --lto full -o "$out/${program%:*}-blood-tuned")
done
cargo build -q --release && cp target/release/engine "$out/engine-rust"
CARGO_TARGET_DIR=target/fat cargo build -q --release --config 'profile.release.lto="fat"' --config profile.release.codegen-units=1
cp target/fat/release/engine "$out/engine-rust-tuned"
lister() { # lister NAME FLAGS
  local folder=target/erased/$1 name source externs=()
  mkdir -p "$folder"
  for name in rules shapes board moves generate; do
    source=rules/src/lib.rs
    if [ $name != rules ]; then source=target/erased/$name.rs; python3 bench/erase.py verified/$name/src/lib.rt > "$source"; fi
    rustc --edition 2024 -C overflow-checks=on $2 -A warnings --crate-type rlib --crate-name $name -L "$folder" \
      ${externs[@]+"${externs[@]}"} -o "$folder/lib$name.rlib" "$source"
    externs+=(--extern "$name=$folder/lib$name.rlib")
  done
  rustc --edition 2024 -C overflow-checks=on $2 --crate-name lister -L "$folder" "${externs[@]}" -o "$out/lister-$1" bench/lister.rs
}
lister rust "-C opt-level=3"
lister rust-tuned "-C opt-level=3 -C codegen-units=1 -C lto=fat"
python3 bench/run.py "$out" "$@"
