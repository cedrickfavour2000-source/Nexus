//! Guard, config and CLI integration tests added for 0.2.1.
#![allow(clippy::unwrap_used, clippy::expect_used, clippy::panic)]
use nexus_challenge_engine::*;
use std::io::Write;
use std::process::{Command, Stdio};
use std::sync::Arc;

fn page(origin: &str, selectors: &[&str]) -> PageSnapshot {
    PageSnapshot {
        session_id: "s".into(),
        page_id: "p".into(),
        origin: origin.into(),
        url: format!("{origin}/"),
        title: None,
        frames: vec![],
        selectors: selectors.iter().map(|s| s.to_string()).collect(),
        resource_urls: vec![],
        signals: Default::default(),
    }
}

#[test]
fn verification_refused_for_unlisted_origin() {
    let mut e = ChallengeEngine::new(
        ChallengeDetector::default(),
        EngineConfig {
            authorized_origins: vec!["https://owned.example".into()],
            allow_test_verifiers: true,
        },
    );
    e.register_verifier(Arc::new(TestVerifier::new(
        ["https://owned.example"],
        [Provider::Turnstile],
        true,
    )));
    let d = e
        .classify_or_unsupported(&page("https://third-party.example", &[".cf-turnstile"]))
        .unwrap();
    assert!(matches!(
        e.verify_authorized(d, "t".into(), "k".into(), None),
        Err(EngineError::UnauthorizedOrigin)
    ));
}

#[test]
fn test_verifier_refused_unless_allowed() {
    let mut e = ChallengeEngine::new(
        ChallengeDetector::default(),
        EngineConfig {
            authorized_origins: vec!["https://owned.example".into()],
            allow_test_verifiers: false,
        },
    );
    e.register_verifier(Arc::new(TestVerifier::new(
        ["https://owned.example"],
        [Provider::Turnstile],
        true,
    )));
    let d = e
        .classify_or_unsupported(&page("https://owned.example", &[".cf-turnstile"]))
        .unwrap();
    assert!(matches!(
        e.verify_authorized(d, "t".into(), "k".into(), None),
        Err(EngineError::NoVerifier)
    ));
}

#[test]
fn clean_page_and_generic_signal() {
    let d = ChallengeDetector::default();
    let mut p = page("https://a.example", &["#main"]);
    assert!(d.detect_all(&p).is_empty());
    p.signals.insert("challenge_detected".into(), "true".into());
    let found = d.detect_all(&p);
    assert_eq!(found.len(), 1);
    assert_eq!(found[0].provider, Provider::Generic);
    let quiet = ChallengeDetector::new(
        ProviderRegistry::default(),
        DetectionConfig {
            minimum_confidence: 0.45,
            include_generic_challenge_signals: false,
        },
    );
    assert!(quiet.detect_all(&p).is_empty());
}

#[test]
fn selector_needles_cover_registry() {
    let n = ProviderRegistry::default().selector_needles();
    assert!(n.contains(&".cf-turnstile") && n.contains(&".g-recaptcha"));
    let mut sorted = n.clone();
    sorted.dedup();
    assert_eq!(sorted.len(), n.len());
}

fn cli(args: &[&str], stdin: &str) -> (i32, String) {
    let mut c = Command::new(env!("CARGO_BIN_EXE_nexus-challenge"))
        .args(args)
        .env_remove("NEXUS_CHALLENGE_CONFIG")
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()
        .expect("spawn");
    c.stdin
        .take()
        .expect("stdin")
        .write_all(stdin.as_bytes())
        .expect("write");
    let o = c.wait_with_output().expect("wait");
    (
        o.status.code().unwrap_or(-1),
        String::from_utf8_lossy(&o.stdout).into_owned(),
    )
}

#[test]
fn cli_detect_reports_human_needed() {
    let snap = serde_json::to_string(&page("https://shop.example", &[".h-captcha"])).unwrap();
    let (code, out) = cli(&["detect"], &snap);
    assert_eq!(code, 3);
    let v: serde_json::Value = serde_json::from_str(&out).unwrap();
    assert_eq!(v["status"], "human_needed");
    assert_eq!(v["detections"][0]["provider"], "hcaptcha");
}

#[test]
fn cli_clean_and_errors() {
    let snap = serde_json::to_string(&page("https://shop.example", &[])).unwrap();
    assert_eq!(cli(&["detect"], &snap).0, 0);
    assert_eq!(cli(&["detect"], "not json").0, 2);
    assert_eq!(
        cli(&["detect", "--config", "/nonexistent.json"], &snap).0,
        2
    );
    assert_eq!(cli(&["bogus"], "").0, 2);
    let (code, out) = cli(&["selectors"], "");
    assert_eq!(code, 0);
    assert!(out.contains(".cf-turnstile"));
}
