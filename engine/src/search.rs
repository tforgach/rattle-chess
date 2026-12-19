//! Iterative deepening alpha-beta. Nothing here needs to be right for the
//! engine to play legally: `best_move` only ever returns a legal move.

use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Duration, Instant};

use rules::{Kind, Move, Position, fen};

use crate::eval::{evaluate, has_pieces, is_dead_draw, value};
use crate::hash::Keys;

const INFINITE: i32 = 32_000;
const MATE: i32 = 31_000;
/// Scores beyond this are mates, at most `MAX_PLY` away.
const MATE_BOUND: i32 = 30_000;
const MAX_PLY: usize = 100;
const TABLE_SIZE: usize = 1 << 20;

#[derive(Clone, Copy)]
pub struct Limits {
    pub depth: i32,
    pub nodes: u64,
    /// Don't start another depth after this long.
    pub soft: Option<Duration>,
    /// Give up in the middle of one after this long.
    pub hard: Option<Duration>,
}

#[derive(Clone, Copy, PartialEq)]
enum Bound {
    Exact,
    Lower,
    Upper,
}

#[derive(Clone, Copy)]
struct Entry {
    key: u64,
    best: Option<Move>,
    score: i32,
    depth: i32,
    bound: Bound,
}

pub struct Searcher {
    keys: Keys,
    table: Vec<Option<Entry>>,
    killers: Vec<[Option<Move>; 2]>,
    history: Vec<i32>, // By from and to squares.
    path: Vec<u64>,    // Hashes of the game's positions, and then of the line being searched.
    nodes: u64,
    start: Instant,
    limits: Limits,
    stop: Arc<AtomicBool>,
    stopped: bool,
}

/// A mate score counts plies from the root, but the table has to count them
/// from the stored position.
fn to_table(score: i32, ply: usize) -> i32 {
    if score > MATE_BOUND {
        score + ply as i32
    } else if score < -MATE_BOUND {
        score - ply as i32
    } else {
        score
    }
}

fn from_table(score: i32, ply: usize) -> i32 {
    if score > MATE_BOUND {
        score - ply as i32
    } else if score < -MATE_BOUND {
        score + ply as i32
    } else {
        score
    }
}

fn is_tactical(position: &Position, mv: Move) -> bool {
    position.at(mv.to).is_some()
        || mv.promotion == Some(Kind::Queen)
        || (position.en_passant() == Some(mv.to) && position.holds(mv.from, position.turn(), Kind::Pawn))
}

impl Searcher {
    pub fn new(stop: Arc<AtomicBool>) -> Searcher {
        Searcher {
            keys: Keys::new(),
            table: vec![None; TABLE_SIZE],
            killers: vec![[None; 2]; MAX_PLY + 1],
            history: vec![0; 4096],
            path: Vec::new(),
            nodes: 0,
            start: Instant::now(),
            limits: Limits { depth: 1, nodes: u64::MAX, soft: None, hard: None },
            stop,
            stopped: false,
        }
    }

    pub fn clear(&mut self) {
        self.table = vec![None; TABLE_SIZE];
    }

    /// The best move found, which is always legal, or `None` if there is none.
    /// `earlier` holds the game's positions before this one.
    pub fn best_move(&mut self, position: &Position, earlier: &[Position], limits: Limits) -> Option<Move> {
        self.start = Instant::now();
        self.limits = limits;
        self.nodes = 0;
        self.stopped = false;
        self.killers = vec![[None; 2]; MAX_PLY + 1];
        self.history = vec![0; 4096];
        self.path = Vec::new();
        for old in earlier {
            let hash = self.keys.hash(old);
            self.path.push(hash);
        }

        let legal = position.legal_moves();
        if legal.is_empty() {
            return None;
        }
        let mut best = legal[0];
        let mut depth = 1;
        while depth <= limits.depth {
            let score = self.search(position, depth, 0, -INFINITE, INFINITE, false);
            if self.stopped {
                break;
            }
            let line = self.line(position, depth);
            if !line.is_empty() {
                best = line[0];
            }
            self.report(depth, score, &line);
            if let Some(soft) = limits.soft {
                if self.start.elapsed() >= soft {
                    break;
                }
            }
            depth += 1;
        }
        // The search is untrusted, so check its answer.
        if position.is_legal(best) { Some(best) } else { Some(legal[0]) }
    }

    fn report(&self, depth: i32, score: i32, line: &[Move]) {
        let millis = self.start.elapsed().as_millis() as u64;
        let shown = if score > MATE_BOUND {
            format!("mate {}", (MATE - score + 1) / 2)
        } else if score < -MATE_BOUND {
            format!("mate -{}", (MATE + score) / 2)
        } else {
            format!("cp {score}")
        };
        let mut text = format!(
            "info depth {depth} score {shown} nodes {} nps {} time {millis} pv",
            self.nodes,
            self.nodes * 1000 / millis.max(1),
        );
        for &mv in line {
            text.push(' ');
            text.push_str(&fen::write_move(mv));
        }
        println!("{text}");
    }

    /// The expected line of play, read from the table.
    fn line(&self, position: &Position, depth: i32) -> Vec<Move> {
        let mut line = Vec::new();
        let mut here = *position;
        while (line.len() as i32) < depth {
            let best = match self.probe(self.keys.hash(&here)) {
                Some(entry) => entry.best,
                None => None,
            };
            let Some(mv) = best else { break };
            let Some(next) = here.play(mv) else { break };
            line.push(mv);
            here = next;
        }
        line
    }

    fn probe(&self, key: u64) -> Option<Entry> {
        match self.table[key as usize % TABLE_SIZE] {
            Some(entry) if entry.key == key => Some(entry),
            _ => None,
        }
    }

    fn check_limits(&mut self) {
        if self.nodes >= self.limits.nodes {
            self.stopped = true;
        }
        if self.nodes % 1024 == 0 {
            if self.stop.load(Ordering::SeqCst) {
                self.stopped = true;
            }
            if let Some(hard) = self.limits.hard {
                if self.start.elapsed() >= hard {
                    self.stopped = true;
                }
            }
        }
    }

    /// Whether this position already occurred since the last irreversible move.
    fn is_repetition(&self, key: u64, halfmoves: u32) -> bool {
        let mut back = 2;
        while back <= halfmoves as usize && back <= self.path.len() {
            if self.path[self.path.len() - back] == key {
                return true;
            }
            back += 2;
        }
        false
    }

    fn order(&self, position: &Position, moves: &mut Vec<Move>, first: Option<Move>, ply: usize) {
        let mut scored = Vec::with_capacity(moves.len());
        for &mv in moves.iter() {
            let score = if first == Some(mv) {
                2_000_000
            } else if is_tactical(position, mv) {
                let taken = match position.at(mv.to) {
                    Some(piece) => value(piece.kind),
                    None => 100,
                };
                let mover = match position.at(mv.from) {
                    Some(piece) => value(piece.kind),
                    None => 0,
                };
                1_000_000 + taken * 10 - mover
            } else if self.killers[ply][0] == Some(mv) {
                900_000
            } else if self.killers[ply][1] == Some(mv) {
                800_000
            } else {
                self.history[mv.from as usize * 64 + mv.to as usize]
            };
            scored.push((score, mv));
        }
        scored.sort_by(|a, b| b.0.cmp(&a.0));
        moves.clear();
        for (_, mv) in scored {
            moves.push(mv);
        }
    }

    fn search(
        &mut self,
        position: &Position,
        depth: i32,
        ply: usize,
        mut alpha: i32,
        beta: i32,
        just_passed: bool,
    ) -> i32 {
        let in_check = position.in_check(position.turn());
        let depth = if in_check { depth + 1 } else { depth };
        if ply >= MAX_PLY {
            return evaluate(position);
        }
        if depth <= 0 {
            return self.quiesce(position, ply, alpha, beta);
        }
        self.nodes += 1;
        self.check_limits();
        if self.stopped {
            return 0;
        }

        let key = self.keys.hash(position);
        if ply > 0 && (self.is_repetition(key, position.halfmoves()) || is_dead_draw(position)) {
            return 0;
        }
        let entry = self.probe(key);
        if let Some(entry) = entry {
            let score = from_table(entry.score, ply);
            let enough = match entry.bound {
                Bound::Exact => true,
                Bound::Lower => score >= beta,
                Bound::Upper => score <= alpha,
            };
            if ply > 0 && entry.depth >= depth && enough && position.halfmoves() < 90 {
                return score;
            }
        }

        // If passing is already good enough, some move surely is.
        if ply > 0 && depth >= 3 && !just_passed && beta < MATE_BOUND && has_pieces(position) {
            if let Some(passed) = position.pass() {
                if evaluate(position) >= beta {
                    self.path.push(key);
                    let score = -self.search(&passed, depth - 3, ply + 1, -beta, 1 - beta, true);
                    self.path.pop();
                    if self.stopped {
                        return 0;
                    }
                    if score >= beta {
                        return beta;
                    }
                }
            }
        }

        let mut moves = position.legal_moves();
        if moves.is_empty() {
            return if in_check { ply as i32 - MATE } else { 0 };
        }
        if ply > 0 && position.halfmoves() >= 100 {
            return 0;
        }
        let first = match entry {
            Some(entry) => entry.best,
            None => None,
        };
        self.order(position, &mut moves, first, ply);

        let original = alpha;
        let mut best = -INFINITE;
        let mut best_move = None;
        self.path.push(key);
        for index in 0..moves.len() {
            let mv = moves[index];
            let next = position.apply(mv);
            let quiet = !is_tactical(position, mv);
            let score = if index == 0 {
                -self.search(&next, depth - 1, ply + 1, -beta, -alpha, false)
            } else {
                // Later moves are likely worse, so first only ask whether they
                // beat alpha, and look less deeply at late quiet ones.
                let less = if index >= 4 && depth >= 3 && quiet && !in_check { 1 } else { 0 };
                let mut score =
                    -self.search(&next, depth - 1 - less, ply + 1, -alpha - 1, -alpha, false);
                if score > alpha && (less > 0 || score < beta) {
                    score = -self.search(&next, depth - 1, ply + 1, -beta, -alpha, false);
                }
                score
            };
            if self.stopped {
                break;
            }
            if score > best {
                best = score;
                best_move = Some(mv);
            }
            alpha = alpha.max(score);
            if alpha >= beta {
                if quiet {
                    if self.killers[ply][0] != Some(mv) {
                        self.killers[ply][1] = self.killers[ply][0];
                        self.killers[ply][0] = Some(mv);
                    }
                    let slot = mv.from as usize * 64 + mv.to as usize;
                    self.history[slot] = (self.history[slot] + depth * depth).min(700_000);
                }
                break;
            }
        }
        self.path.pop();
        if self.stopped {
            return 0;
        }

        let bound = if best >= beta {
            Bound::Lower
        } else if best > original {
            Bound::Exact
        } else {
            Bound::Upper
        };
        self.table[key as usize % TABLE_SIZE] =
            Some(Entry { key, best: best_move, score: to_table(best, ply), depth, bound });
        best
    }

    /// Follows captures until the position is quiet enough to evaluate.
    fn quiesce(&mut self, position: &Position, ply: usize, mut alpha: i32, beta: i32) -> i32 {
        self.nodes += 1;
        self.check_limits();
        if self.stopped {
            return 0;
        }
        let still = evaluate(position);
        if still >= beta || ply >= MAX_PLY {
            return still;
        }
        alpha = alpha.max(still);
        let mut best = still;
        let mut moves = Vec::new();
        for mv in position.candidate_moves() {
            if is_tactical(position, mv) {
                moves.push(mv);
            }
        }
        self.order(position, &mut moves, None, ply);
        for mv in moves {
            let next = position.apply(mv);
            if next.in_check(position.turn()) {
                continue;
            }
            let score = -self.quiesce(&next, ply + 1, -beta, -alpha);
            if self.stopped {
                return 0;
            }
            best = best.max(score);
            alpha = alpha.max(score);
            if alpha >= beta {
                break;
            }
        }
        best
    }
}
