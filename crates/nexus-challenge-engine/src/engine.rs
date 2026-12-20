//! Orchestrates detection and origin-gated authorized verification.
use crate::{
    detector::ChallengeDetector,
    model::*,
    verifier::{
        receipt, AuthorizedVerifier, VerificationError, VerificationRequest, VerificationStatus,
    },
};
use std::sync::Arc;
use thiserror::Error;

/// Engine policy.
#[derive(Debug, Clone, Default)]
pub struct EngineConfig {
    /// Exact origins allowed for automatic verification.
    pub authorized_origins: Vec<String>,
    /// Allow test-only verifiers.
    pub allow_test_verifiers: bool,
}
/// Engine errors.
#[derive(Debug, Error)]
pub enum EngineError {
    /// Nothing detected.
    #[error("no challenge was detected")]
    NoChallenge,
    /// Origin not in the allowlist.
    #[error("origin is not authorized for automatic verification")]
    UnauthorizedOrigin,
    /// No eligible verifier.
    #[error("no authorized verifier is registered for this provider")]
    NoVerifier,
    /// Verifier backend failed.
    #[error("verification failed: {0}")]
    Verification(#[from] VerificationError),
}
/// Result of [`ChallengeEngine::verify_authorized`].
#[derive(Debug, Clone)]
#[allow(clippy::large_enum_variant, missing_docs)] // short-lived value; boxing adds nothing
pub enum EngineOutcome {
    /// Verified; resume from `checkpoint`.
    Verified {
        detection: ChallengeDetection,
        receipt: VerificationReceipt,
        checkpoint: Option<WorkflowCheckpoint>,
    },
    /// Verifier said no.
    Rejected {
        detection: ChallengeDetection,
        status: VerificationStatus,
    },
    /// No supported path; hand to a human.
    Unsupported { detection: ChallengeDetection },
}
/// Detection plus authorized verification.
pub struct ChallengeEngine {
    detector: ChallengeDetector,
    config: EngineConfig,
    verifiers: Vec<Arc<dyn AuthorizedVerifier>>,
}
impl ChallengeEngine {
    /// Build an engine.
    pub fn new(detector: ChallengeDetector, config: EngineConfig) -> Self {
        Self {
            detector,
            config,
            verifiers: Vec::new(),
        }
    }
    /// Register a verifier.
    pub fn register_verifier(&mut self, v: Arc<dyn AuthorizedVerifier>) {
        self.verifiers.push(v);
    }
    /// Strongest detection.
    pub fn detect(&self, s: &PageSnapshot) -> Option<ChallengeDetection> {
        self.detector.detect(s)
    }
    /// All detections.
    pub fn detect_all(&self, s: &PageSnapshot) -> Vec<ChallengeDetection> {
        self.detector.detect_all(s)
    }
    /// Verify via an authorized verifier, only for allowlisted origins.
    pub fn verify_authorized(
        &self,
        d: ChallengeDetection,
        token: String,
        idempotency_key: String,
        checkpoint: Option<WorkflowCheckpoint>,
    ) -> Result<EngineOutcome, EngineError> {
        if !self
            .config
            .authorized_origins
            .iter()
            .any(|o| o == &d.origin)
        {
            return Err(EngineError::UnauthorizedOrigin);
        }
        let v = self
            .verifiers
            .iter()
            .find(|v| {
                v.supports(d.provider) && (self.config.allow_test_verifiers || !v.is_test_only())
            })
            .ok_or(EngineError::NoVerifier)?;
        let req = VerificationRequest {
            provider: d.provider,
            origin: d.origin.clone(),
            token,
            idempotency_key,
        };
        let response = v.verify(&req)?;
        match response.status {
            VerificationStatus::Verified => Ok(EngineOutcome::Verified {
                receipt: receipt(d.provider, &response),
                detection: d,
                checkpoint,
            }),
            status => Ok(EngineOutcome::Rejected {
                detection: d,
                status,
            }),
        }
    }
    /// Strongest detection or [`EngineError::NoChallenge`].
    pub fn classify_or_unsupported(
        &self,
        s: &PageSnapshot,
    ) -> Result<ChallengeDetection, EngineError> {
        self.detector.detect(s).ok_or(EngineError::NoChallenge)
    }
}
