//! A UCI chess engine: https://www.chessprogramming.org/UCI

mod eval;
mod hash;
mod judge;
mod search;

use std::io::BufRead;
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};
use std::thread::{JoinHandle, sleep, spawn};
use std::time::Duration;

use judge::Judge;
use rules::moves::perft;
use rules::{Color, Position, fen};
use search::{Limits, Searcher};

const MAX_DEPTH: i32 = 64;

/// `position [startpos | fen ...] [moves ...]`: the position, those
/// before it, and the judge, who followed the same moves.
fn parse_position(words: &[&str]) -> Option<(Position, Vec<Position>, Judge)> {
    let mut index = 0;
    while index < words.len() && words[index] != "moves" {
        index += 1;
    }
    let (mut position, mut judge) = match *words.first()? {
        "startpos" => (Position::start(), Judge::start()),
        "fen" => {
            let position = fen::parse(&words[1..index].join(" "))?;
            (position, Judge::set_up(&position))
        }
        _ => return None,
    };
    let mut earlier = Vec::new();
    for word in words.iter().skip(index + 1) {
        let mv = fen::parse_move(word)?;
        judge = judge.play(mv)?;
        let next = position.play(mv)?;
        earlier.push(position);
        position = next;
    }
    Some((position, earlier, judge))
}

/// The number after a word in a `go` command. Clocks can be negative.
fn number(words: &[&str], name: &str) -> Option<u64> {
    for index in 1..words.len() {
        if words[index - 1] == name {
            return words[index].parse::<i64>().ok().map(|n| n.max(0) as u64);
        }
    }
    None
}

fn parse_limits(words: &[&str], turn: Color) -> Limits {
    let mut limits = Limits { depth: MAX_DEPTH, nodes: u64::MAX, soft: None, hard: None };
    if let Some(depth) = number(words, "depth") {
        limits.depth = depth.clamp(1, MAX_DEPTH as u64) as i32;
    }
    if let Some(nodes) = number(words, "nodes") {
        limits.nodes = nodes;
    }
    if let Some(millis) = number(words, "movetime") {
        limits.hard = Some(Duration::from_millis(millis.saturating_sub(20).max(1)));
        return limits;
    }
    let (clock, bonus) = match turn {
        Color::White => ("wtime", "winc"),
        Color::Black => ("btime", "binc"),
    };
    if let Some(left) = number(words, clock) {
        let bonus = number(words, bonus).unwrap_or(0);
        let moves = number(words, "movestogo").unwrap_or(30).clamp(1, 30);
        let most = (left / 2).min(left.saturating_sub(50)).max(1);
        let target = (left / moves).saturating_add(bonus / 4 * 3).min(most);
        limits.soft = Some(Duration::from_millis(target / 2));
        limits.hard = Some(Duration::from_millis(target.saturating_mul(2).min(most)));
    }
    limits
}

fn finish(running: Option<JoinHandle<Searcher>>, idle: &mut Option<Searcher>) {
    if let Some(handle) = running {
        if let Ok(searcher) = handle.join() {
            *idle = Some(searcher);
        }
    }
}

fn main() {
    let stop = Arc::new(AtomicBool::new(false));
    // The searcher is either idle here, or in the running thread.
    let mut idle = Some(Searcher::new(stop.clone()));
    let mut running: Option<JoinHandle<Searcher>> = None;
    let mut endless = false;
    let mut position = Position::start();
    let mut earlier: Vec<Position> = Vec::new();
    let mut judge = Judge::start();

    for line in std::io::stdin().lock().lines() {
        let Ok(line) = line else { break };
        let words: Vec<&str> = line.split_whitespace().collect();
        if words.is_empty() {
            continue;
        }
        match words[0] {
            "uci" => println!("id name {}\nid author Travis\nuciok", judge::NAME),
            "isready" => println!("readyok"),
            "ucinewgame" => {
                stop.store(true, Ordering::SeqCst);
                finish(running.take(), &mut idle);
                if let Some(searcher) = &mut idle {
                    searcher.clear();
                }
            }
            "position" => match parse_position(&words[1..]) {
                Some((now, before, follower)) => {
                    position = now;
                    earlier = before;
                    judge = follower;
                }
                None => println!("info string invalid position"),
            },
            "go" if words.len() == 3 && words[1] == "perft" => {
                if let Ok(depth) = words[2].parse::<u32>() {
                    println!("nodes {}", perft(&position, depth));
                }
            }
            "go" => {
                stop.store(true, Ordering::SeqCst);
                finish(running.take(), &mut idle);
                stop.store(false, Ordering::SeqCst);
                let limits = parse_limits(&words, position.turn());
                endless = words.contains(&"infinite");
                if let Some(mut searcher) = idle.take() {
                    let (now, before, stop, wait) = (position, earlier.clone(), stop.clone(), endless);
                    let judge = judge;
                    running = Some(spawn(move || {
                        let best = searcher.best_move(&now, &before, limits);
                        // UCI wants no answer to `go infinite` before `stop`.
                        while wait && !stop.load(Ordering::SeqCst) {
                            sleep(Duration::from_millis(5));
                        }
                        // Whatever the search found, only the judge's answer is played.
                        match judge.approve(best) {
                            Some(mv) => println!("bestmove {}", fen::write_move(mv)),
                            None => println!("bestmove 0000"),
                        }
                        searcher
                    }));
                }
            }
            // Not part of UCI: the position and its legal moves, for tools/compare.py.
            "d" => {
                println!("fen {}", fen::write(&position));
                let mut text = String::from("legal");
                for mv in position.legal_moves() {
                    text.push(' ');
                    text.push_str(&fen::write_move(mv));
                }
                println!("{text}");
            }
            "stop" => {
                stop.store(true, Ordering::SeqCst);
                finish(running.take(), &mut idle);
            }
            "quit" => {
                stop.store(true, Ordering::SeqCst);
                break;
            }
            _ => {}
        }
    }
    // At the end of input, let a search with limits finish.
    if endless {
        stop.store(true, Ordering::SeqCst);
    }
    finish(running.take(), &mut idle);
}
