# Rattle and Blood, on the same chess engine

`blood/` is this engine in [Blood](https://github.com/anomalyco/blood), ported function by function: the same algorithms, data types and hash keys. `bench/` times the two, with Rust for scale.

**Blood has no proofs.** Its `shapes`, `board`, `moves`, `generate` and `referee` follow the code in `verified/`, but nothing is proved of them. They are only tested.

## Results

On 28 December 2026: Rattle at `3237c1496`, Blood 0.0.25 and Rust 1.101.0, on an Apple M6. Everything was built for x86-64-v3 Linux, with overflow checks, and ran under Rosetta. Times are the median of 7 rounds, in milliseconds. Instructions are in millions.

| Work | Rattle | Blood | Rust | Rattle's instructions | Blood's | Rust's |
|---|--:|--:|--:|--:|--:|--:|
| Search: start, depth 9 | 127 | **118** | 145 | 1976 | 1729 | **1612** |
| Search: kiwipete, depth 7 | 201 | **180** | 234 | 3096 | 2625 | **2477** |
| Search: middlegame, depth 7 | 106 | **91** | 115 | 1584 | 1360 | **1268** |
| Search: ending, depth 11 | **134** | 143 | 188 | 2029 | 1826 | **1812** |
| Perft: start, depth 5 | **192** | 227 | 297 | 4600 | **3905** | 3916 |
| Perft: kiwipete, depth 4 | 394 | **252** | 407 | 6208 | **4398** | 4540 |
| Proved lister: kiwipete, depth 3 | **177** | 283 | 499 | **2782** | 3705 | 5864 |
| Proved lister: middlegame, depth 3 | **166** | 279 | 489 | **2642** | 3642 | 5740 |

- For search and perft, Rattle's column is the verified engine from `docker/build.sh`. An unproved `-O3` build of it executes the same number of instructions.
- The "proved lister" is `generate::legal_moves` and `moves::after`, whose source is proved. Its benchmark program is built with `-O3` and isn't proved itself. Rust gets that source without its contracts, from `erase.py`.
- Every build gave the same answers: the same counts, and the same nodes, score and line at each depth.

**What this shows:**

- **Rattle is faster on the proved lister**, by 1.6 to 1.7 times, and with 25 to 27% fewer instructions.
- **Blood is somewhat ahead on the engine**. It executes 10 to 29% fewer instructions than Rattle in all six rows, and is faster in four of them.
- **Close calls aren't settled.** Rosetta translates x86-64 to ARM and favours some code over other code. Blood's `--opt 3 --lto full` is up to 1.7 times slower than its default here, but no more than 2% slower on ARM, and mostly faster. A real x86-64 computer may rank the engines differently.

On the Mac itself, without Rosetta, Rattle can't take part. Blood and Rust, in milliseconds:

| Work | Blood | Blood, tuned | Rust | Rust, tuned |
|---|--:|--:|--:|--:|
| Search: start, depth 9 | 103 | 94 | 92 | 92 |
| Search: kiwipete, depth 7 | 157 | 146 | 150 | 149 |
| Search: middlegame, depth 7 | 79 | 72 | 79 | 78 |
| Search: ending, depth 11 | 128 | 130 | 108 | 107 |
| Perft: start, depth 5 | 205 | 169 | 128 | 127 |
| Perft: kiwipete, depth 4 | 270 | 226 | 267 | 269 |
| Proved lister: kiwipete, depth 3 | 108 | 107 | 183 | 123 |
| Proved lister: middlegame, depth 3 | 105 | 105 | 175 | 119 |

Tuned is `--opt 3 --lto full` for Blood, and `lto = "fat"` with one codegen unit for Rust.

## Running it

Get Rattle's compiler and the verified engine first, as in the [main README](../README.md). Then install Blood, for the Mac and for the container:

```sh
curl -fsSLo /tmp/blood-install.sh https://blood-lang.org/install.sh
mkdir -p toolchain/blood-mac toolchain/blood-linux
sh /tmp/blood-install.sh --version 0.0.25 --root "$PWD/toolchain/blood-mac"
docker run --rm --platform linux/amd64 -v "$PWD/toolchain/blood-linux:/blood" -v /tmp/blood-install.sh:/install.sh:ro \
    rattle-build sh /install.sh --version 0.0.25 --root /blood
```

```sh
bench/build.sh       # build every variant, in about a minute
bench/run.sh         # time them: leave the computer alone for a minute
bench/count.sh       # count instructions with QEMU, which the first run builds
bench/native.sh      # Blood and Rust, without Docker
```

To test the Blood engine:

```sh
(cd blood && ../toolchain/blood-mac/bin/blood test --release)
ENGINE=target/native/engine-blood python tools/compare.py
```
