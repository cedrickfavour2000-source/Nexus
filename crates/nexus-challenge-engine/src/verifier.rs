//! Authorized verification extension point.
use crate::model::{now_ms, Provider, VerificationReceipt};
use serde::{Deserialize, Serialize};
use std::collections::HashSet;
use thiserror::Error;

/// Request to verify a provider token.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct VerificationRequest {
    /// Provider.
    pub provider: Provider,
    /// Origin.
    pub origin: String,
    /// Opaque token supplied by an authorized application integration.
    pub token: String,
    /// Replay/idempotency key.
    pub idempotency_key: String,
}
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
/// Verifier verdict.
#[allow(missing_docs)]
pub enum VerificationStatus {
    Verified,
    Rejected,
    Expired,
    Duplicate,
    Unavailable,
}
/// Verifier response.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct VerificationResponse {
    /// Verdict.
    pub status: VerificationStatus,
    /// Provider reference.
    pub provider_reference: Option<String>,
    /// Reason.
    pub reason: Option<String>,
}
/// Verifier errors.
#[derive(Debug, Error)]
#[allow(missing_docs)]
pub enum VerificationError {
    #[error("origin is not authorized for this verifier")]
    UnauthorizedOrigin,
    #[error("provider is not supported by this verifier")]
    UnsupportedProvider,
    #[error("verification backend error: {0}")]
    Backend(String),
}
/// Implement in a trusted service. Call the provider's official validation API;
/// keep secrets server-side and enforce hostname/action/expiry/replay checks.
pub trait AuthorizedVerifier: Send + Sync {
    /// Whether this verifier handles `provider`.
    fn supports(&self, provider: Provider) -> bool;
    /// Test-only verifiers are refused unless explicitly allowed.
    fn is_test_only(&self) -> bool {
        false
    }
    /// Verify a token.
    fn verify(
        &self,
        request: &VerificationRequest,
    ) -> Result<VerificationResponse, VerificationError>;
}
/// Fixture verifier for tests; marked test-only.
pub struct TestVerifier {
    allowed_origins: HashSet<String>,
    providers: HashSet<Provider>,
    pass: bool,
}
impl TestVerifier {
    /// Build a test verifier.
    pub fn new<I, S>(
        allowed_origins: I,
        providers: impl IntoIterator<Item = Provider>,
        pass: bool,
    ) -> Self
    where
        I: IntoIterator<Item = S>,
        S: Into<String>,
    {
        Self {
            allowed_origins: allowed_origins.into_iter().map(Into::into).collect(),
            providers: providers.into_iter().collect(),
            pass,
        }
    }
}
impl AuthorizedVerifier for TestVerifier {
    fn supports(&self, p: Provider) -> bool {
        self.providers.contains(&p)
    }
    fn is_test_only(&self) -> bool {
        true
    }
    fn verify(&self, r: &VerificationRequest) -> Result<VerificationResponse, VerificationError> {
        if !self.allowed_origins.contains(&r.origin) {
            return Err(VerificationError::UnauthorizedOrigin);
        }
        if !self.supports(r.provider) {
            return Err(VerificationError::UnsupportedProvider);
        }
        Ok(VerificationResponse {
            status: if self.pass && !r.token.trim().is_empty() {
                VerificationStatus::Verified
            } else {
                VerificationStatus::Rejected
            },
            provider_reference: Some(format!("test:{}", r.idempotency_key)),
            reason: None,
        })
    }
}
pub(crate) fn receipt(provider: Provider, response: &VerificationResponse) -> VerificationReceipt {
    VerificationReceipt {
        provider,
        verified: response.status == VerificationStatus::Verified,
        checked_at_ms: now_ms(),
        provider_reference: response.provider_reference.clone(),
        reason: response.reason.clone(),
    }
}
