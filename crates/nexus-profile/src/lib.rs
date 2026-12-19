use nexus_core::{NexusError, ProfileId, ProfileSummary, ProfileStatus};
use serde::{Deserialize, Serialize};
use std::{fs, path::{Path, PathBuf}, time::{SystemTime, UNIX_EPOCH}};

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum FingerprintMode {
    Native,                 // expose the actual browser/OS values
    ConsistentPrivacy,      // reduce entropy consistently; no random per-request mutation
    CustomResearch,         // explicit values for owned-site QA and compatibility testing
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FingerprintProfile {
    pub mode: FingerprintMode,
    pub user_agent: Option<String>,
    pub platform: Option<String>,
    pub language: String,
    pub languages: Vec<String>,
    pub timezone: String,
    pub geolocation: Option<GeoLocation>,
    pub viewport_width: u32,
    pub viewport_height: u32,
    pub device_scale_factor: f64,
    pub color_scheme: String,
    pub reduced_motion: bool,
    pub hardware_concurrency: Option<u8>,
    pub device_memory_gb: Option<u8>,
    pub notes: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct GeoLocation { pub latitude: f64, pub longitude: f64, pub accuracy_m: f64 }

impl Default for FingerprintProfile {
    fn default() -> Self {
        Self {
            mode: FingerprintMode::ConsistentPrivacy,
            user_agent: None, platform: None,
            language: "en-US".into(), languages: vec!["en-US".into(), "en".into()],
            timezone: "UTC".into(), geolocation: None,
            viewport_width: 1365, viewport_height: 768, device_scale_factor: 1.0,
            color_scheme: "light".into(), reduced_motion: false,
            hardware_concurrency: None, device_memory_gb: None,
            notes: Some("Consistent privacy defaults. Values are applied only where supported by the selected engine.".into()),
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ProfileConfig {
    pub id: ProfileId,
    pub name: String,
    pub created_at_unix: u64,
    pub fingerprint: FingerprintProfile,
    pub proxy: Option<ProxyConfig>,
    /// Stable seed for upstream JS fingerprint values (0..=u32::MAX).
    pub fingerprint_seed: Option<u32>,
    /// Upstream built-in identity pool index (not an arbitrary UA string).
    pub obscura_identity_index: Option<u8>,
    pub startup_urls: Vec<String>,
    pub isolated_storage: bool,
    pub notes: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ProxyConfig {
    pub scheme: String,
    pub host: String,
    pub port: u16,
    pub username_env: Option<String>,
    pub password_env: Option<String>,
}

pub struct ProfileStore { root: PathBuf }
impl ProfileStore {
    pub fn new(root: impl AsRef<Path>) -> Result<Self, NexusError> {
        let root = root.as_ref().to_path_buf();
        fs::create_dir_all(&root)?;
        set_private(&root)?;
        Ok(Self { root })
    }
    pub fn root(&self) -> &Path { &self.root }
    pub fn create(&self, name: &str, fingerprint: FingerprintProfile) -> Result<ProfileConfig, NexusError> {
        validate_name(name)?;
        let id = ProfileId::new();
        let dir = self.profile_dir(&id);
        if dir.exists() { return Err(NexusError::ProfileExists); }
        fs::create_dir_all(&dir)?;
        set_private(&dir)?;
        for child in ["Default", "Cache", "Downloads", "Extensions", "Logs", "Snapshots"] {
            let p = dir.join(child); fs::create_dir_all(&p)?; set_private(&p)?;
        }
        let now = SystemTime::now().duration_since(UNIX_EPOCH).unwrap_or_default().as_secs();
        let cfg = ProfileConfig { id: id.clone(), name: name.into(), created_at_unix: now,
            fingerprint, proxy: None, fingerprint_seed: None, obscura_identity_index: None,
            startup_urls: vec![], isolated_storage: true, notes: None };
        self.write(&cfg)?;
        Ok(cfg)
    }
    pub fn write(&self, cfg: &ProfileConfig) -> Result<(), NexusError> {
        validate_name(&cfg.name)?;
        if cfg.fingerprint.timezone.trim().is_empty() || cfg.fingerprint.timezone.len() > 128 {
            return Err(NexusError::InvalidProfileName);
        }
        if let Some(g) = &cfg.fingerprint.geolocation {
            if !g.latitude.is_finite() || !g.longitude.is_finite() || !g.accuracy_m.is_finite()
                || !(-90.0..=90.0).contains(&g.latitude) || !(-180.0..=180.0).contains(&g.longitude)
                || g.accuracy_m <= 0.0 {
                return Err(NexusError::InvalidProfileName);
            }
        }
        let dir = self.profile_dir(&cfg.id);
        fs::create_dir_all(&dir)?; set_private(&dir)?;
        let tmp = dir.join("profile.json.tmp");
        fs::write(&tmp, serde_json::to_vec_pretty(cfg)?)?;
        set_private(&tmp)?;
        fs::rename(tmp, dir.join("profile.json"))?;
        Ok(())
    }
    pub fn get(&self, id: &ProfileId) -> Result<ProfileConfig, NexusError> {
        let p = self.profile_dir(id).join("profile.json");
        if !p.exists() { return Err(NexusError::ProfileNotFound); }
        Ok(serde_json::from_slice(&fs::read(p)?)?)
    }
    pub fn list(&self) -> Result<Vec<ProfileSummary>, NexusError> {
        let mut out = Vec::new();
        for ent in fs::read_dir(&self.root)? {
            let ent = ent?; if !ent.file_type()?.is_dir() { continue; }
            let p = ent.path().join("profile.json"); if !p.exists() { continue; }
            let cfg: ProfileConfig = serde_json::from_slice(&fs::read(p)?)?;
            out.push(ProfileSummary { id: cfg.id, name: cfg.name,
                status: ProfileStatus::Stopped, created_at_unix: cfg.created_at_unix });
        }
        out.sort_by(|a,b| a.name.to_lowercase().cmp(&b.name.to_lowercase()));
        Ok(out)
    }
    pub fn delete(&self, id: &ProfileId) -> Result<(), NexusError> {
        let p = self.profile_dir(id);
        if !p.exists() { return Err(NexusError::ProfileNotFound); }
        fs::remove_dir_all(p)?; Ok(())
    }
    pub fn profile_dir(&self, id: &ProfileId) -> PathBuf { self.root.join(id.0.to_string()) }
}
fn validate_name(s: &str) -> Result<(), NexusError> {
    if s.trim().is_empty() || s.len() > 64 || s.chars().any(|c| !(c.is_alphanumeric() || " _-.".contains(c))) {
        return Err(NexusError::InvalidProfileName);
    } Ok(())
}
#[cfg(unix)]
fn set_private(p: &Path) -> Result<(), NexusError> {
    use std::os::unix::fs::PermissionsExt;
    fs::set_permissions(p, fs::Permissions::from_mode(0o700))?; Ok(())
}
#[cfg(not(unix))]
fn set_private(_p: &Path) -> Result<(), NexusError> { Ok(()) }

#[cfg(test)]
mod tests {
    use super::*;
    #[test] fn profiles_are_separate() {
        let tmp = std::env::temp_dir().join(format!("nexus-test-{}", uuid::Uuid::new_v4()));
        let store = ProfileStore::new(&tmp).unwrap();
        let a = store.create("Research A", FingerprintProfile::default()).unwrap();
        let b = store.create("Research B", FingerprintProfile::default()).unwrap();
        assert_ne!(store.profile_dir(&a.id), store.profile_dir(&b.id));
        assert!(store.get(&a.id).unwrap().isolated_storage);
        store.delete(&a.id).unwrap(); store.delete(&b.id).unwrap();
        let _ = fs::remove_dir_all(tmp);
    }
}
