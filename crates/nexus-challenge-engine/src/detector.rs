//! Heuristic challenge detection over a [`PageSnapshot`].
use crate::{model::*, registry::ProviderRegistry};

/// Detector tuning.
#[derive(Debug, Clone)]
pub struct DetectionConfig {
    /// Minimum confidence to report.
    pub minimum_confidence: f32,
    /// Honour the host `challenge_detected` signal.
    pub include_generic_challenge_signals: bool,
}
impl Default for DetectionConfig {
    fn default() -> Self {
        Self {
            minimum_confidence: 0.45,
            include_generic_challenge_signals: true,
        }
    }
}
/// Matches page observations against provider signatures.
#[derive(Debug, Clone)]
pub struct ChallengeDetector {
    registry: ProviderRegistry,
    config: DetectionConfig,
}
impl Default for ChallengeDetector {
    fn default() -> Self {
        Self::new(ProviderRegistry::default(), DetectionConfig::default())
    }
}
impl ChallengeDetector {
    /// Build with a registry and config.
    pub fn new(registry: ProviderRegistry, config: DetectionConfig) -> Self {
        Self { registry, config }
    }
    /// Every matching signature (several widgets can coexist).
    pub fn detect_all(&self, page: &PageSnapshot) -> Vec<ChallengeDetection> {
        let mut found = Vec::new();
        for sig in self.registry.signatures() {
            let mut evidence = Vec::new();
            for needle in &sig.url_contains {
                if page.url.contains(needle) || page.frames.iter().any(|f| f.url.contains(needle)) {
                    evidence.push(format!("url:{needle}"));
                }
            }
            for needle in &sig.selector_contains {
                if page.selectors.iter().any(|s| s.contains(needle)) {
                    evidence.push(format!("selector:{needle}"));
                }
            }
            for needle in &sig.resource_contains {
                if page.resource_urls.iter().any(|s| s.contains(needle)) {
                    evidence.push(format!("resource:{needle}"));
                }
            }
            if evidence.is_empty() {
                continue;
            }
            let confidence = (0.35 + evidence.len() as f32 * 0.18).min(0.99);
            if confidence >= self.config.minimum_confidence {
                found.push(ChallengeDetection {
                    id: uuid::Uuid::new_v4(),
                    provider: sig.provider,
                    kind: sig.kind,
                    confidence,
                    evidence,
                    origin: page.origin.clone(),
                    session_id: page.session_id.clone(),
                    page_id: page.page_id.clone(),
                    detected_at_ms: now_ms(),
                });
            }
        }
        if found.is_empty()
            && self.config.include_generic_challenge_signals
            && page
                .signals
                .get("challenge_detected")
                .map(|v| v == "true")
                .unwrap_or(false)
        {
            found.push(ChallengeDetection {
                id: uuid::Uuid::new_v4(),
                provider: Provider::Generic,
                kind: ChallengeKind::Unknown,
                confidence: 0.5,
                evidence: vec!["host_signal:challenge_detected".into()],
                origin: page.origin.clone(),
                session_id: page.session_id.clone(),
                page_id: page.page_id.clone(),
                detected_at_ms: now_ms(),
            });
        }
        if found.is_empty() {
            tracing::trace!(page_id = %page.page_id, "no challenge detected");
        } else {
            for d in &found {
                tracing::debug!(page_id = %d.page_id, origin = %d.origin, provider = ?d.provider,
                    kind = ?d.kind, confidence = d.confidence, evidence = ?d.evidence, "challenge detected");
            }
        }
        found
    }
    /// Backwards-compatible convenience method; returns the strongest match.
    pub fn detect(&self, page: &PageSnapshot) -> Option<ChallengeDetection> {
        self.detect_all(page)
            .into_iter()
            .max_by(|a, b| a.confidence.total_cmp(&b.confidence))
    }
}
