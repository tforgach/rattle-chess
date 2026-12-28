# Rattle Chess

A chess engine whose moves are proved to be legal, in [Rattle](https://github.com/anthropics/rattle).

**Proved:** `legal_moves` in `verified/generate` lists every legal move and nothing else, for any position, by the rules in `spec/src/Rules.antt`. `after` in `verified/moves` gives the position that those rules say. The proofs use no axioms.

The engine plays only what `verified/referee` approves. That crate is proved to start from the rules' starting position, to follow each move by the rules, to approve only legal moves, and to give up only if there are none. `docker/build.sh` builds the whole engine as an executable with a verdict, which also covers memory safety. Cargo's build is for quick tests and has no proofs.

**Not proved, or not yet:**

- That the text the engine prints is the move that the referee approved, or that it read your moves right. This conversion, in `engine/src/judge.rs` and `main.rs`, is short and tested.
- Anything about the search, which uses the plain move generator in `rules/`. It doesn't matter for legality, since the referee checks its answer.
- That the list has no duplicates, how draws work, reading FEN and UCI, and anything about how well it plays.
- That the rules are those of chess. They are tested against python-chess, and are for people to read.
- Rattle itself, which is a research preview with known holes. See its threat model.

| Folder | Contents |
|---|---|
| `verified/` | The proved crates: `shapes`, `board`, `moves`, `generate` and `referee`, each built on the one before. |
| `rules/` | The plain version of positions, legal moves and FEN, which the search uses. |
| `engine/` | Search, evaluation and UCI. `judge.rs` hands the search's answer to the proved referee. |
| `spec/src/Rules.antt` | **The rules of chess**, as definitions in AnTT. The proofs are about these, so they are the part to read with care. |
| `tools/check_spec.py` | Compares those rules with python-chess, and checks that it notices mistakes planted in them. |
| `tools/compare.py` | Compares the engine with python-chess, and plays games. |
| `tools/play.py` | A board in your browser, to play against the engine at levels from about 400 to 2400 Elo, and review your games. It can drill you in openings, move by move, with Claude as an optional coach that speaks up when you make a mistake. |
| `tools/human.py` | How it plays at 1400 and below: it overlooks the kinds of moves that people do. |
| `tools/web/` | The page that it shows: plain HTML, CSS and JavaScript, with nothing to build or install. |
| `tools/coach.py` | The coach. It uses the `claude` command and its sign-in, so it needs [Claude Code](https://claude.com/claude-code) and counts towards your Claude plan. |
| `tools/openings.json` | The opening lines, and why each move is played. |

**On this branch:** `blood/` is the same engine in [Blood](https://github.com/anomalyco/blood), without proofs, and [`bench/`](bench/README.md) compares the speed of the two.

## Running

```sh
cargo test                    # move counts of the standard perft positions
cargo build --release         # then add target/release/engine to a UCI chess app,
python3 tools/play.py         # or play against it in your browser
python tools/compare.py       # needs `pip install chess`
```

## Plan

1. [x] A plain engine, tested with Cargo.
2. [x] Build Rattle's compiler, and compile this with it.
3. [x] Write a short spec of chess in AnTT, and test it.
4. [x] Prove that `legal_moves` gives exactly the moves that the spec allows.
5. [x] Make the engine play through the proved code.
6. [ ] Add a fast bitboard version, and prove that it meets the same spec.

## Using Rattle on a Mac

Rattle only targets x86-64 Linux, so we run it in Docker, which emulates that on an Apple chip. Give Docker 18 GB of memory and 4 GB of swap.

```sh
docker build --platform linux/amd64 -t rattle-build docker
docker run --rm --platform linux/amd64 -v rattle-src:/rattle rattle-build \
    bash -c "git clone https://github.com/anthropics/rattle . && git checkout 3237c1496bb7566637d2bacf51c67d8c984d4e56"
```

Then build the compiler once, with the command at the top of `docker/bootstrap.sh`. It took about three hours on an M6 with 12 cores, and `docker/status.command` shows its progress. The result is in the volume `rattle-src`, and `toolchain/rattle` is a copy that Git ignores.

```sh
docker/build.sh                                      # check every proof, and build the engine
docker/run.sh                                        # run it: a chess app can use this as a UCI engine
ENGINE=docker/run.sh python3 tools/play.py           # play against it in your browser
ENGINE=docker/run.sh python tools/compare.py         # test that build
docker/prove.sh build //chess/verified/...           # check every proof
docker/cross.sh                                      # run the proved code beside the plain engine's
```

## Credits

- [Rattle](https://github.com/anthropics/rattle), by Anthropic. `docker/bootstrap.sh` is adapted from its `bootstrap.sh`, under the Apache License 2.0.
- The evaluation tables are Tomasz Michniewski's, from the [Chess Programming Wiki](https://www.chessprogramming.org/Simplified_Evaluation_Function).
- The tests compare with [python-chess](https://github.com/niklasf/python-chess), which isn't included here.
- Most of the code and proofs were written by Claude, with Claude Code.

## License

Copyright 2026 Travis Forgach. Under the [Apache License 2.0](LICENSE). `docker/bootstrap.sh` is adapted from Rattle, Copyright 2026 Anthropic PBC, under the same license.
