//! Original v0.2.0 behaviour tests (kept unchanged).
#![allow(clippy::unwrap_used)]
use nexus_challenge_engine::*;
use std::sync::Arc;

fn snapshot(selectors: Vec<String>, resources: Vec<String>, url: &str) -> PageSnapshot {
    PageSnapshot {
        session_id: "s1".into(),
        page_id: "p1".into(),
        origin: "https://owned.example".into(),
        url: url.into(),
        title: None,
        frames: vec![],
        selectors,
        resource_urls: resources,
        signals: Default::default(),
    }
}
#[test]
fn detects_turnstile() {
    let s = snapshot(
        vec![".cf-turnstile".into()],
        vec!["https://challenges.cloudflare.com/turnstile/v0/api.js".into()],
        "https://owned.example",
    );
    assert!(ChallengeDetector::default()
        .detect_all(&s)
        .iter()
        .any(|d| d.provider == Provider::Turnstile));
}
#[test]
fn detects_multiple_taxonomies() {
    let d = ChallengeDetector::default();
    let cases = vec![
        (
            vec![".rc-imageselect-tile".into()],
            vec![],
            "",
            ChallengeKind::ImageSelection,
        ),
        (
            vec![".rc-audiochallenge".into()],
            vec![],
            "",
            ChallengeKind::AudioRecognition,
        ),
        (
            vec![".geetest_slider".into()],
            vec![],
            "",
            ChallengeKind::Slider,
        ),
        (
            vec![".arkose-rotation".into()],
            vec![],
            "",
            ChallengeKind::ObjectRotation,
        ),
        (
            vec!["[data-object-matching]".into()],
            vec![],
            "",
            ChallengeKind::ObjectMatching,
        ),
        (
            vec![".captcha-text".into()],
            vec![],
            "",
            ChallengeKind::TextRecognition,
        ),
        (
            vec!["[data-pow-challenge]".into()],
            vec![],
            "",
            ChallengeKind::ProofOfWork,
        ),
        (
            vec!["[data-behavioral-challenge]".into()],
            vec![],
            "",
            ChallengeKind::BehavioralVerification,
        ),
    ];
    for (sel, res, url, kind) in cases {
        let s = snapshot(sel, res, url);
        assert!(
            d.detect_all(&s).iter().any(|x| x.kind == kind),
            "missing {kind:?}"
        );
    }
}
#[test]
fn test_verifier_is_origin_gated() {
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
    let s = snapshot(
        vec![".cf-turnstile".into()],
        vec![],
        "https://owned.example",
    );
    let d = e.classify_or_unsupported(&s).unwrap();
    assert!(matches!(
        e.verify_authorized(d, "fixture-token".into(), "idem".into(), None)
            .unwrap(),
        EngineOutcome::Verified { .. }
    ));
}
#[test]
fn fixture_solver_handles_all_fixture_families() {
    let solver = FixturePuzzleSolver;
    let fixtures = vec![
        FixturePuzzle::Slider {
            track_width_px: 300,
            piece_left_px: 10,
            piece_target_left_px: 130,
        },
        FixturePuzzle::ImageSelection {
            labels: vec!["cat".into(), "bus".into(), "cat".into()],
            target_label: "cat".into(),
        },
        FixturePuzzle::ObjectRotation {
            current_degrees: 0,
            target_degrees: 180,
            step_degrees: 30,
        },
        FixturePuzzle::ObjectMatching {
            left: vec!["a".into(), "b".into()],
            right: vec!["b".into(), "a".into()],
        },
        FixturePuzzle::TextRecognition {
            fixture_text: "NEXUS-TEST".into(),
        },
        FixturePuzzle::AudioRecognition {
            fixture_transcript: "fixture transcript".into(),
        },
        FixturePuzzle::InteractiveSequence {
            required_sequence: vec!["a".into(), "b".into()],
            available: vec!["b".into(), "a".into()],
        },
        FixturePuzzle::ProofOfWork {
            nonce_start: 10,
            expected_nonce: 42,
        },
    ];
    for p in fixtures {
        let family = p.family();
        assert!(solver.supports(family));
        assert!(solver
            .solve_fixture(PuzzleScope::OwnedTestFixture, &p)
            .is_ok());
    }
}
#[test]
fn fixture_solver_refuses_live_challenges() {
    let p = FixturePuzzle::TextRecognition {
        fixture_text: "not a live answer".into(),
    };
    assert!(matches!(
        FixturePuzzleSolver.solve_fixture(PuzzleScope::ThirdPartyLiveChallenge, &p),
        Err(PuzzleError::UnauthorizedScope)
    ));
}
