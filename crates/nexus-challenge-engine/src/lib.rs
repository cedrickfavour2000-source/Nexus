//! NEXUS Challenge Engine v0.2
//!
//! Provider-neutral challenge taxonomy, heuristic detection, authorized verification,
//! deterministic owned-fixture puzzle evaluation, and workflow continuity.
//!
//! This crate does not defeat third-party bot protections or solve live CAPTCHA payloads.
//! A detected live challenge is meant to be handed to a human (see NEXUS Shield).
//!
//! ```
//! use nexus_challenge_engine::{ChallengeDetector, PageSnapshot};
//! let page: PageSnapshot = serde_json::from_str(r#"{
//!   "session_id":"s","page_id":"p","origin":"https://shop.example",
//!   "url":"https://shop.example/login","selectors":[".cf-turnstile"]}"#).unwrap_or_else(|e| panic!("{e}"));
//! assert!(!ChallengeDetector::default().detect_all(&page).is_empty());
//! ```
mod config;
mod detector;
mod engine;
mod model;
mod puzzle;
mod registry;
mod verifier;
pub use config::{ChallengeConfig, ConfigError};
pub use detector::{ChallengeDetector, DetectionConfig};
pub use engine::{ChallengeEngine, EngineConfig, EngineError, EngineOutcome};
pub use model::*;
pub use puzzle::{
    FixturePuzzle, FixturePuzzleSolver, PuzzleAnswer, PuzzleError, PuzzleFamily, PuzzleScope,
    PuzzleSolver,
};
pub use registry::{ProviderRegistry, ProviderSignature};
pub use verifier::{
    AuthorizedVerifier, TestVerifier, VerificationError, VerificationRequest, VerificationResponse,
    VerificationStatus,
};
