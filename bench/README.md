# Rattle and Blood, on the same chess engine

`blood/` is this engine in [Blood](https://github.com/anomalyco/blood), ported function by function: the same algorithms, data types and hash keys. `bench/` times the two, with Rust for scale.

**Blood has no proofs.** Its `shapes`, `board`, `moves`, `generate` and `referee` follow the code in `verified/`, but nothing is proved of them. They are only tested.

## Results

**Blood is faster on the engine, and the two are about level on the proved lister.** These are milliseconds on three x86-64 processors, from [GitHub's machines](https://github.com/tforgach/rattle-chess/actions/runs/52343035178) on 28 December 2026. Each is the median of 22 rounds, on two machines. The compilers are Rattle at `3237c1496`, Blood 0.0.25 and Rust 1.101.0, all with overflow checks, for x86-64-v3.

| Work | EPYC 9V45: Rattle | Blood | Rust | EPYC 9V74: Rattle | Blood | Rust | Xeon 6975P-C: Rattle | Blood | Rust |
|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| Search: start, depth 9 | 145 | 122 | **120** | 177 | **147** | 150 | 181 | **146** | 150 |
| Search: kiwipete, depth 7 | 222 | **176** | 192 | 276 | **215** | 239 | 290 | **216** | 243 |
| Search: middlegame, depth 7 | 115 | **96** | 99 | 142 | **115** | 124 | 150 | **114** | 125 |
| Search: ending, depth 11 | 163 | 150 | **146** | 194 | 175 | **170** | 204 | **173** | 178 |
| Perft: start, depth 5 | 203 | 165 | **151** | 260 | 218 | **207** | 246 | **197** | 200 |
| Perft: kiwipete, depth 4 | 396 | **206** | 313 | 508 | **243** | 397 | 548 | **285** | 404 |
| Proved lister: kiwipete, depth 3 | 150 | **145** | 250 | **211** | 218 | 340 | 203 | **173** | 341 |
| Proved lister: middlegame, depth 3 | 143 | **143** | 243 | **201** | 215 | 333 | 191 | **170** | 333 |

- **Search:** Blood takes 14 to 21% less time than Rattle on average over the four positions, depending on the machine. It is ahead in each position on all six machines.
- **Perft:** Blood takes 16 to 20% less time from the start position, and about half the time on kiwipete.
- **Proved lister:** the two are within 7% on the AMD processors, and Blood takes 11 to 15% less time on the Intel one.
- **Variants:** Rattle's `--whole-program` and Blood's `--opt 3 --lto full` change none of this. The first is up to 8% faster and the second is mostly slower than the default. The workflow's log has them all.

For search and perft, Rattle's column is the verified engine from `docker/build.sh`. The "proved lister" is `generate::legal_moves` and `moves::after`, whose source is proved, but its benchmark program is built with `-O3` and isn't proved itself. Rust gets that source without its contracts, from `erase.py`. Every build gave the same answers: the same counts, and the same nodes, score and line at each depth.

### Don't trust times from Rosetta

On an Apple M6, where Rosetta translates the same programs to ARM, Rattle looked 1.6 to 1.7 times *faster* than Blood on the proved lister, and ahead in two of the six engine rows. None of that holds on a real x86-64 processor. `bench/run.sh` runs that way on a Mac, so use it to check that all builds agree, and the workflow `bench` for times.

Instructions don't depend on the computer, but don't settle it either. Rattle executes 25 to 27% fewer than Blood on the lister, for about the same time. In millions:

| Work | Rattle | Blood | Rust |
|---|--:|--:|--:|
| Search: start, depth 9 | 1976 | 1729 | **1612** |
| Search: kiwipete, depth 7 | 3096 | 2625 | **2477** |
| Search: middlegame, depth 7 | 1584 | 1360 | **1268** |
| Search: ending, depth 11 | 2029 | 1826 | **1812** |
| Perft: start, depth 5 | 4600 | **3905** | 3916 |
| Perft: kiwipete, depth 4 | 6208 | **4398** | 4540 |
| Proved lister: kiwipete, depth 3 | **2782** | 3705 | 5864 |
| Proved lister: middlegame, depth 3 | **2642** | 3642 | 5740 |

### On ARM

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
bench/run.sh         # time them, but see above about Rosetta
bench/count.sh       # count instructions with QEMU, which the first run builds
bench/native.sh      # Blood and Rust, without Docker
```

The workflow `bench` times the programs of the release [`blood-chess-programs`](https://github.com/tforgach/rattle-chess/releases/tag/blood-chess-programs), which `bench/build.sh` made. After changing the engine, upload them again and update the hash in `.github/workflows/bench.yml`.

To test the Blood engine:

```sh
(cd blood && ../toolchain/blood-mac/bin/blood test --release)
ENGINE=target/native/engine-blood python tools/compare.py
```
