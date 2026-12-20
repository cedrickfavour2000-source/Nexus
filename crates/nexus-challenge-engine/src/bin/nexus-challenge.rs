//! `nexus-challenge`: detection CLI used by the NEXUS control plane.
//!
//! ```text
//! nexus-challenge detect [--config FILE]   < page-snapshot.json   > report.json
//! nexus-challenge selectors                                       > ["…", …]
//! nexus-challenge --version
//! ```
//!
//! `detect` reads one [`PageSnapshot`] JSON object on stdin and prints
//! `{"challenge": bool, "status": "clear"|"human_needed", "detections": [...]}`.
//! It never attempts to solve anything. Exit codes: 0 clear, 3 human needed,
//! 2 usage/config/input error. Logs go to stderr (`RUST_LOG`, default `warn`).
use nexus_challenge_engine::{ChallengeConfig, ChallengeDetector, PageSnapshot, ProviderRegistry};
use serde::Serialize;
use std::io::Read;
use std::path::PathBuf;
use std::process::ExitCode;

#[derive(Serialize)]
struct Report<'a> {
    challenge: bool,
    status: &'a str,
    detections: Vec<nexus_challenge_engine::ChallengeDetection>,
}

fn usage() -> ExitCode {
    eprintln!(
        "usage: nexus-challenge detect [--config FILE] < snapshot.json | selectors | --version"
    );
    ExitCode::from(2)
}

fn fail(msg: impl std::fmt::Display) -> ExitCode {
    tracing::error!("{msg}");
    eprintln!("nexus-challenge: {msg}");
    ExitCode::from(2)
}

fn main() -> ExitCode {
    let filter = tracing_subscriber::EnvFilter::try_from_default_env()
        .unwrap_or_else(|_| tracing_subscriber::EnvFilter::new("warn"));
    tracing_subscriber::fmt()
        .with_env_filter(filter)
        .with_writer(std::io::stderr)
        .with_ansi(false)
        .init();

    let args: Vec<String> = std::env::args().skip(1).collect();
    match args.first().map(String::as_str) {
        Some("--version") => {
            println!("nexus-challenge {}", env!("CARGO_PKG_VERSION"));
            ExitCode::SUCCESS
        }
        Some("selectors") => {
            match serde_json::to_string(&ProviderRegistry::default().selector_needles()) {
                Ok(s) => {
                    println!("{s}");
                    ExitCode::SUCCESS
                }
                Err(e) => fail(e),
            }
        }
        Some("detect") => {
            let config_path = match args.get(1).map(String::as_str) {
                None => None,
                Some("--config") => match args.get(2) {
                    Some(p) => Some(PathBuf::from(p)),
                    None => return usage(),
                },
                Some(_) => return usage(),
            };
            detect(config_path)
        }
        _ => usage(),
    }
}

fn detect(config_path: Option<PathBuf>) -> ExitCode {
    let cfg = match ChallengeConfig::load(config_path.as_deref()) {
        Ok(c) => c,
        Err(e) => return fail(e),
    };
    let mut input = String::new();
    if let Err(e) = std::io::stdin()
        .take(8 * 1024 * 1024)
        .read_to_string(&mut input)
    {
        return fail(format!("cannot read stdin: {e}"));
    }
    let page: PageSnapshot = match serde_json::from_str(&input) {
        Ok(p) => p,
        Err(e) => return fail(format!("invalid page snapshot: {e}")),
    };
    let detector = ChallengeDetector::new(ProviderRegistry::default(), cfg.detection());
    let detections = detector.detect_all(&page);
    let challenge = !detections.is_empty();
    let report = Report {
        challenge,
        status: if challenge { "human_needed" } else { "clear" },
        detections,
    };
    match serde_json::to_string(&report) {
        Ok(s) => {
            println!("{s}");
            if challenge {
                tracing::info!(url = %page.url, "challenge detected; human handoff required");
                ExitCode::from(3)
            } else {
                ExitCode::SUCCESS
            }
        }
        Err(e) => fail(e),
    }
}
