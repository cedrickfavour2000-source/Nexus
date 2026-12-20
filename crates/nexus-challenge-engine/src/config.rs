//! Runtime configuration loaded from a JSON file and/or environment variables.
//!
//! Precedence: built-in defaults, then the JSON file, then environment
//! variables. Unknown JSON fields are rejected so typos are caught early.
//!
//! | Variable | Meaning |
//! |---|---|
//! | `NEXUS_CHALLENGE_CONFIG` | Path to a JSON config file (used when no path is passed) |
//! | `NEXUS_CHALLENGE_MIN_CONFIDENCE` | `0.0..=1.0`, minimum detection confidence |
//! | `NEXUS_CHALLENGE_GENERIC_SIGNALS` | `true`/`false`, honour host `challenge_detected` signal |
//! | `NEXUS_CHALLENGE_AUTHORIZED_ORIGINS` | Comma-separated exact origins you own |
//! | `NEXUS_CHALLENGE_ALLOW_TEST_VERIFIERS` | `true`/`false`, allow test-only verifiers |
use crate::{detector::DetectionConfig, engine::EngineConfig};
use serde::{Deserialize, Serialize};
use std::path::Path;
use thiserror::Error;

/// Errors raised while loading configuration.
#[derive(Debug, Error)]
pub enum ConfigError {
    /// The config file could not be read.
    #[error("cannot read config file {path}: {source}")]
    Io {
        /// File path.
        path: String,
        /// Underlying error.
        #[source]
        source: std::io::Error,
    },
    /// The config file is not valid JSON for [`ChallengeConfig`].
    #[error("invalid config file {path}: {source}")]
    Parse {
        /// File path.
        path: String,
        /// Underlying error.
        #[source]
        source: serde_json::Error,
    },
    /// An environment variable or field had an invalid value.
    #[error("invalid value for {key}: {value:?} ({reason})")]
    Invalid {
        /// Variable or field name.
        key: String,
        /// Offending value.
        value: String,
        /// Why it was rejected.
        reason: &'static str,
    },
}

/// Serializable configuration for detection and verification.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields, default)]
pub struct ChallengeConfig {
    /// Minimum confidence (0.0..=1.0) for a detection to be reported.
    pub minimum_confidence: f32,
    /// Report a generic challenge when the host sets `signals.challenge_detected = "true"`.
    pub include_generic_challenge_signals: bool,
    /// Exact origins (`scheme://host[:port]`) NEXUS is authorized to verify. Empty = none.
    pub authorized_origins: Vec<String>,
    /// Allow verifiers marked test-only. Keep `false` in production.
    pub allow_test_verifiers: bool,
}

impl Default for ChallengeConfig {
    fn default() -> Self {
        let d = DetectionConfig::default();
        Self {
            minimum_confidence: d.minimum_confidence,
            include_generic_challenge_signals: d.include_generic_challenge_signals,
            authorized_origins: Vec::new(),
            allow_test_verifiers: false,
        }
    }
}

impl ChallengeConfig {
    /// Load defaults, then `path` (or `$NEXUS_CHALLENGE_CONFIG`), then env overrides.
    pub fn load(path: Option<&Path>) -> Result<Self, ConfigError> {
        let env_path = std::env::var_os("NEXUS_CHALLENGE_CONFIG");
        let file = path
            .map(Path::to_path_buf)
            .or_else(|| env_path.map(Into::into));
        let mut cfg = match file {
            Some(p) => Self::from_file(&p)?,
            None => Self::default(),
        };
        cfg.apply_env(|k| std::env::var(k).ok())?;
        cfg.validate()?;
        Ok(cfg)
    }

    /// Parse a JSON config file.
    pub fn from_file(path: &Path) -> Result<Self, ConfigError> {
        let shown = path.display().to_string();
        let text = std::fs::read_to_string(path).map_err(|source| ConfigError::Io {
            path: shown.clone(),
            source,
        })?;
        serde_json::from_str(&text).map_err(|source| ConfigError::Parse {
            path: shown,
            source,
        })
    }

    /// Apply overrides from a variable lookup (injectable for tests).
    pub fn apply_env<F: Fn(&str) -> Option<String>>(&mut self, get: F) -> Result<(), ConfigError> {
        if let Some(v) = get("NEXUS_CHALLENGE_MIN_CONFIDENCE") {
            self.minimum_confidence = v
                .trim()
                .parse()
                .map_err(|_| invalid("NEXUS_CHALLENGE_MIN_CONFIDENCE", &v, "not a number"))?;
        }
        if let Some(v) = get("NEXUS_CHALLENGE_GENERIC_SIGNALS") {
            self.include_generic_challenge_signals =
                parse_bool("NEXUS_CHALLENGE_GENERIC_SIGNALS", &v)?;
        }
        if let Some(v) = get("NEXUS_CHALLENGE_AUTHORIZED_ORIGINS") {
            self.authorized_origins = v
                .split(',')
                .map(str::trim)
                .filter(|s| !s.is_empty())
                .map(String::from)
                .collect();
        }
        if let Some(v) = get("NEXUS_CHALLENGE_ALLOW_TEST_VERIFIERS") {
            self.allow_test_verifiers = parse_bool("NEXUS_CHALLENGE_ALLOW_TEST_VERIFIERS", &v)?;
        }
        Ok(())
    }

    /// Check value ranges and origin syntax.
    pub fn validate(&self) -> Result<(), ConfigError> {
        if !(0.0..=1.0).contains(&self.minimum_confidence) {
            return Err(invalid(
                "minimum_confidence",
                &self.minimum_confidence.to_string(),
                "must be within 0.0..=1.0",
            ));
        }
        for o in &self.authorized_origins {
            let ok = (o.starts_with("https://") || o.starts_with("http://"))
                && !o.trim_end_matches('/').contains(['?', '#'])
                && o.splitn(4, '/').nth(3).is_none_or(str::is_empty);
            if !ok {
                return Err(invalid(
                    "authorized_origins",
                    o,
                    "must be an exact origin like https://example.com",
                ));
            }
        }
        Ok(())
    }

    /// Detector settings derived from this config.
    pub fn detection(&self) -> DetectionConfig {
        DetectionConfig {
            minimum_confidence: self.minimum_confidence,
            include_generic_challenge_signals: self.include_generic_challenge_signals,
        }
    }

    /// Engine settings derived from this config.
    pub fn engine(&self) -> EngineConfig {
        EngineConfig {
            authorized_origins: self.authorized_origins.clone(),
            allow_test_verifiers: self.allow_test_verifiers,
        }
    }
}

fn invalid(key: &str, value: &str, reason: &'static str) -> ConfigError {
    ConfigError::Invalid {
        key: key.to_string(),
        value: value.to_string(),
        reason,
    }
}

fn parse_bool(key: &str, v: &str) -> Result<bool, ConfigError> {
    match v.trim().to_ascii_lowercase().as_str() {
        "1" | "true" | "yes" | "on" => Ok(true),
        "0" | "false" | "no" | "off" => Ok(false),
        _ => Err(invalid(key, v, "expected true/false")),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::collections::HashMap;

    fn env(pairs: &[(&str, &str)]) -> impl Fn(&str) -> Option<String> {
        let m: HashMap<String, String> = pairs
            .iter()
            .map(|(k, v)| (k.to_string(), v.to_string()))
            .collect();
        move |k| m.get(k).cloned()
    }

    #[test]
    fn env_overrides() {
        let mut c = ChallengeConfig::default();
        c.apply_env(env(&[
            ("NEXUS_CHALLENGE_MIN_CONFIDENCE", "0.7"),
            ("NEXUS_CHALLENGE_GENERIC_SIGNALS", "off"),
            (
                "NEXUS_CHALLENGE_AUTHORIZED_ORIGINS",
                "https://a.example, https://b.example:8443",
            ),
        ]))
        .ok();
        assert!((c.minimum_confidence - 0.7).abs() < f32::EPSILON);
        assert!(!c.include_generic_challenge_signals);
        assert_eq!(c.authorized_origins.len(), 2);
        assert!(c.validate().is_ok());
    }

    #[test]
    fn rejects_bad_values() {
        let mut c = ChallengeConfig::default();
        assert!(c
            .apply_env(env(&[("NEXUS_CHALLENGE_MIN_CONFIDENCE", "high")]))
            .is_err());
        assert!(c
            .apply_env(env(&[("NEXUS_CHALLENGE_GENERIC_SIGNALS", "maybe")]))
            .is_err());
        c.minimum_confidence = 1.5;
        assert!(c.validate().is_err());
        c.minimum_confidence = 0.5;
        c.authorized_origins = vec!["https://a.example/path".into()];
        assert!(c.validate().is_err());
        c.authorized_origins = vec!["a.example".into()];
        assert!(c.validate().is_err());
    }

    #[test]
    fn file_round_trip_and_unknown_fields() {
        let dir = std::env::temp_dir().join(format!("ncfg-{}", uuid::Uuid::new_v4()));
        assert!(std::fs::create_dir_all(&dir).is_ok());
        let good = dir.join("good.json");
        let bad = dir.join("bad.json");
        assert!(std::fs::write(
            &good,
            r#"{"minimum_confidence":0.6,"authorized_origins":["https://owned.example"]}"#
        )
        .is_ok());
        assert!(std::fs::write(&bad, r#"{"minimum_confidance":0.6}"#).is_ok());
        let c = ChallengeConfig::from_file(&good);
        assert!(matches!(c, Ok(ref c) if c.authorized_origins == ["https://owned.example"]));
        assert!(matches!(
            ChallengeConfig::from_file(&bad),
            Err(ConfigError::Parse { .. })
        ));
        assert!(matches!(
            ChallengeConfig::from_file(&dir.join("none.json")),
            Err(ConfigError::Io { .. })
        ));
        let _ = std::fs::remove_dir_all(dir);
    }
}
