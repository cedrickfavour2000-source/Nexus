//! Provider signatures used by the detector.
use crate::model::{ChallengeKind, Provider};

/// Needles that identify one provider/kind pair.
#[derive(Debug, Clone)]
pub struct ProviderSignature {
    /// Provider.
    pub provider: Provider,
    /// Kind.
    pub kind: ChallengeKind,
    /// Substrings of the page or frame URL.
    pub url_contains: Vec<&'static str>,
    /// Substrings of matched CSS selectors.
    pub selector_contains: Vec<&'static str>,
    /// Substrings of loaded resource URLs.
    pub resource_contains: Vec<&'static str>,
}

/// Ordered list of signatures.
#[derive(Debug, Clone)]
pub struct ProviderRegistry {
    signatures: Vec<ProviderSignature>,
}

impl Default for ProviderRegistry {
    fn default() -> Self {
        use ChallengeKind as K;
        use Provider as P;
        Self {
            signatures: vec![
                ProviderSignature {
                    provider: P::Recaptcha,
                    kind: K::Checkbox,
                    url_contains: vec!["google.com/recaptcha", "recaptcha.net/recaptcha"],
                    selector_contains: vec![".g-recaptcha", "#recaptcha"],
                    resource_contains: vec!["recaptcha/api.js"],
                },
                ProviderSignature {
                    provider: P::Recaptcha,
                    kind: K::ImageSelection,
                    url_contains: vec!["recaptcha/api2/bframe"],
                    selector_contains: vec![".rc-imageselect", ".rc-imageselect-tile"],
                    resource_contains: vec!["recaptcha/api2/bframe"],
                },
                ProviderSignature {
                    provider: P::Recaptcha,
                    kind: K::AudioRecognition,
                    url_contains: vec![],
                    selector_contains: vec![".rc-audiochallenge"],
                    resource_contains: vec!["recaptcha/api2/payload"],
                },
                ProviderSignature {
                    provider: P::Recaptcha,
                    kind: K::RiskScore,
                    url_contains: vec![],
                    selector_contains: vec![".grecaptcha-badge"],
                    resource_contains: vec!["recaptcha/enterprise.js"],
                },
                ProviderSignature {
                    provider: P::Turnstile,
                    kind: K::Invisible,
                    url_contains: vec!["challenges.cloudflare.com/turnstile"],
                    selector_contains: vec![".cf-turnstile", "input[name='cf-turnstile-response']"],
                    resource_contains: vec!["turnstile/v0/api.js"],
                },
                ProviderSignature {
                    provider: P::Turnstile,
                    kind: K::ManagedInterstitial,
                    url_contains: vec!["/cdn-cgi/challenge-platform/"],
                    selector_contains: vec!["#challenge-running", "#challenge-stage"],
                    resource_contains: vec!["challenge-platform"],
                },
                ProviderSignature {
                    provider: P::Hcaptcha,
                    kind: K::Checkbox,
                    url_contains: vec!["hcaptcha.com"],
                    selector_contains: vec![".h-captcha", "#hcaptcha"],
                    resource_contains: vec!["hcaptcha.com/1/api.js"],
                },
                ProviderSignature {
                    provider: P::Hcaptcha,
                    kind: K::ImageSelection,
                    url_contains: vec!["newassets.hcaptcha.com"],
                    selector_contains: vec![".task-image", ".challenge-container"],
                    resource_contains: vec!["hcaptcha.com"],
                },
                ProviderSignature {
                    provider: P::Hcaptcha,
                    kind: K::AudioRecognition,
                    url_contains: vec![],
                    selector_contains: vec![".audio-challenge"],
                    resource_contains: vec!["hcaptcha.com"],
                },
                ProviderSignature {
                    provider: P::Arkose,
                    kind: K::InteractivePuzzle,
                    url_contains: vec!["arkoselabs.com", "funcaptcha.com"],
                    selector_contains: vec![".arkose", "#arkose-container"],
                    resource_contains: vec!["arkoselabs.com"],
                },
                ProviderSignature {
                    provider: P::Arkose,
                    kind: K::ObjectRotation,
                    url_contains: vec![],
                    selector_contains: vec![".arkose-rotation", ".funcaptcha-rotation"],
                    resource_contains: vec![],
                },
                ProviderSignature {
                    provider: P::GeeTest,
                    kind: K::Slider,
                    url_contains: vec!["geetest.com", "gt4.geetest.com"],
                    selector_contains: vec![".geetest_holder", ".geetest_slider"],
                    resource_contains: vec!["geetest.com"],
                },
                ProviderSignature {
                    provider: P::GeeTest,
                    kind: K::InteractiveSequence,
                    url_contains: vec![],
                    selector_contains: vec![".geetest_slide", ".geetest_click"],
                    resource_contains: vec![],
                },
                ProviderSignature {
                    provider: P::AwsWaf,
                    kind: K::ManagedInterstitial,
                    url_contains: vec!["awswaf.com", "aws-waf-token"],
                    selector_contains: vec!["#aws-waf-captcha"],
                    resource_contains: vec!["awswaf"],
                },
                ProviderSignature {
                    provider: P::Generic,
                    kind: K::TextRecognition,
                    url_contains: vec![],
                    selector_contains: vec![".captcha-text", "input[name='captcha']"],
                    resource_contains: vec![],
                },
                ProviderSignature {
                    provider: P::Generic,
                    kind: K::BehavioralVerification,
                    url_contains: vec![],
                    selector_contains: vec!["[data-behavioral-challenge]"],
                    resource_contains: vec![],
                },
                ProviderSignature {
                    provider: P::Generic,
                    kind: K::ProofOfWork,
                    url_contains: vec![],
                    selector_contains: vec!["[data-pow-challenge]"],
                    resource_contains: vec![],
                },
                ProviderSignature {
                    provider: P::Generic,
                    kind: K::ObjectMatching,
                    url_contains: vec![],
                    selector_contains: vec!["[data-object-matching]"],
                    resource_contains: vec![],
                },
            ],
        }
    }
}
impl ProviderRegistry {
    /// All signatures.
    pub fn signatures(&self) -> &[ProviderSignature] {
        &self.signatures
    }
    /// Add a custom signature.
    pub fn register(&mut self, signature: ProviderSignature) {
        self.signatures.push(signature);
    }
    /// Every distinct CSS selector needle, so a host page probe can report which are present.
    pub fn selector_needles(&self) -> Vec<&'static str> {
        let mut v: Vec<&'static str> = self
            .signatures
            .iter()
            .flat_map(|s| s.selector_contains.iter().copied())
            .collect();
        v.sort_unstable();
        v.dedup();
        v
    }
}
