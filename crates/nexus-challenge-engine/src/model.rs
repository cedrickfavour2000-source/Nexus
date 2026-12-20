//! Data model: providers, challenge taxonomy, page observations and events.
use serde::{Deserialize, Serialize};
use std::collections::BTreeMap;
use uuid::Uuid;

/// Challenge vendor a detection was attributed to.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Provider {
    /// Google reCAPTCHA (v2, v3, Enterprise).
    Recaptcha,
    /// Cloudflare Turnstile and managed challenge pages.
    Turnstile,
    /// hCaptcha.
    Hcaptcha,
    /// Arkose Labs / FunCaptcha.
    Arkose,
    /// GeeTest.
    GeeTest,
    /// AWS WAF CAPTCHA / challenge.
    AwsWaf,
    /// Site-specific or host-signalled challenge.
    Generic,
}

/// What kind of interaction a challenge asks for.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ChallengeKind {
    /// "I'm not a robot" checkbox.
    Checkbox,
    /// Runs without visible UI.
    Invisible,
    /// Background score only.
    RiskScore,
    /// Pick matching image tiles.
    ImageSelection,
    /// Multi-step interactive puzzle.
    InteractivePuzzle,
    /// Drag a slider piece.
    Slider,
    /// Rotate an object upright.
    ObjectRotation,
    /// Match objects across sets.
    ObjectMatching,
    /// Type distorted text.
    TextRecognition,
    /// Transcribe audio.
    AudioRecognition,
    /// Click items in order.
    InteractiveSequence,
    /// Browser computes a proof of work.
    ProofOfWork,
    /// Behavioural (mouse/timing) check.
    BehavioralVerification,
    /// Full-page interstitial ("checking your browser").
    ManagedInterstitial,
    /// Could not be classified.
    Unknown,
}

/// Lifecycle state of a challenge in a workflow.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ChallengeStatus {
    /// Seen on the page.
    Detected,
    /// Provider and kind assigned.
    Classified,
    /// Waiting for a person or an authorized verifier.
    AwaitingAuthorizedVerification,
    /// Verified by an authorized verifier.
    Verified,
    /// Verification rejected.
    Rejected,
    /// Token or challenge expired.
    Expired,
    /// No supported path; hand to a human.
    Unsupported,
    /// Internal failure.
    Failed,
}

/// One frame (iframe) seen on the page.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FrameObservation {
    /// Frame URL.
    pub url: String,
    /// Frame document title, if known.
    #[serde(default)]
    pub title: Option<String>,
}

/// Non-secret observation of a page, built by the host (CDP/MCP layer).
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PageSnapshot {
    /// Browser/agent session id.
    pub session_id: String,
    /// Tab/page id.
    pub page_id: String,
    /// Page origin, `scheme://host[:port]`.
    pub origin: String,
    /// Full page URL.
    pub url: String,
    /// Document title.
    #[serde(default)]
    pub title: Option<String>,
    /// Frames on the page.
    #[serde(default)]
    pub frames: Vec<FrameObservation>,
    /// CSS selectors that matched at least one element.
    #[serde(default)]
    pub selectors: Vec<String>,
    /// Script/resource URLs loaded by the page.
    #[serde(default)]
    pub resource_urls: Vec<String>,
    /// Host-provided signals, e.g. `challenge_detected = "true"`.
    #[serde(default)]
    pub signals: BTreeMap<String, String>,
}

/// A challenge found on a page.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ChallengeDetection {
    /// Unique detection id.
    pub id: Uuid,
    /// Attributed provider.
    pub provider: Provider,
    /// Challenge kind.
    pub kind: ChallengeKind,
    /// Heuristic confidence 0.0..=1.0.
    pub confidence: f32,
    /// Matched needles, e.g. `selector:.cf-turnstile`.
    pub evidence: Vec<String>,
    /// Page origin.
    pub origin: String,
    /// Session id.
    pub session_id: String,
    /// Page id.
    pub page_id: String,
    /// Detection time (ms since Unix epoch).
    pub detected_at_ms: u128,
}

/// Audit event for a challenge state change.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ChallengeEvent {
    /// Detection id.
    pub challenge_id: Uuid,
    /// Provider.
    pub provider: Provider,
    /// Kind.
    pub kind: ChallengeKind,
    /// New status.
    pub status: ChallengeStatus,
    /// Session id.
    pub session_id: String,
    /// Page id.
    pub page_id: String,
    /// Origin.
    pub origin: String,
    /// Event time (ms since Unix epoch).
    pub at_ms: u128,
    /// Free-form detail.
    #[serde(default)]
    pub detail: Option<String>,
}

/// Where a workflow should resume after a challenge is handled.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct WorkflowCheckpoint {
    /// Workflow id.
    pub workflow_id: String,
    /// Session id.
    pub session_id: String,
    /// Page id.
    pub page_id: String,
    /// URL to resume at.
    pub url: String,
    /// Step name.
    pub step: String,
    /// Creation time (ms since Unix epoch).
    pub created_at_ms: u128,
    /// Opaque host-owned data. Never store credentials, tokens, or challenge answers.
    #[serde(default)]
    pub metadata: BTreeMap<String, String>,
}

/// Result of an authorized verification.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct VerificationReceipt {
    /// Provider.
    pub provider: Provider,
    /// Whether verification passed.
    pub verified: bool,
    /// Check time (ms since Unix epoch).
    pub checked_at_ms: u128,
    /// Provider reference id.
    pub provider_reference: Option<String>,
    /// Reason on failure.
    pub reason: Option<String>,
}

pub(crate) fn now_ms() -> u128 {
    use std::time::{SystemTime, UNIX_EPOCH};
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_millis()
}
