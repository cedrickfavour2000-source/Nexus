//! Engine process supervisor. The engine CLI contract is intentionally supplied
//! as an explicit executable + arguments after auditing the pinned upstream CLI.
use nexus_core::{NexusError, ProfileId};
use nexus_profile::{ProfileConfig, ProfileStore};
use std::{collections::HashMap, path::PathBuf, process::{Child, Command, Stdio}};

pub struct RunningProfile { pub child: Child, pub pid: u32 }
pub struct Supervisor { engine: PathBuf, store: ProfileStore, running: HashMap<ProfileId, RunningProfile> }
impl Supervisor {
    pub fn new(engine: PathBuf, store: ProfileStore) -> Self { Self { engine, store, running: HashMap::new() } }
    pub fn is_running(&mut self, id: &ProfileId) -> bool {
        if let Some(p) = self.running.get_mut(id) {
            match p.child.try_wait() { Ok(None) => true, _ => false }
        } else { false }
    }
    pub fn start(&mut self, id: &ProfileId, args: &[String]) -> Result<u32, NexusError> {
        if self.is_running(id) { return Err(NexusError::AlreadyRunning); }
        let cfg: ProfileConfig = self.store.get(id)?;
        let dir = self.store.profile_dir(id);
        let mut cmd = Command::new(&self.engine);
        cmd.args(args).arg("--storage-dir").arg(&dir)
            .stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::piped());
        // Proxy credentials are deliberately not copied into process arguments.
        if let Some(proxy) = cfg.proxy {
            let mut url = format!("{}://{}:{}", proxy.scheme, proxy.host, proxy.port);
            if let (Some(user_key), Some(pass_key)) = (proxy.username_env, proxy.password_env) {
                if let (Ok(user), Ok(pass)) = (std::env::var(user_key), std::env::var(pass_key)) {
                    // Credentials are injected only into the child process environment.
                    url = format!("{}://{}:{}@{}:{}", proxy.scheme, user, pass, proxy.host, proxy.port);
                }
            }
            cmd.env("OBSCURA_PROXY", url);
        }
        // These are documented by the pinned upstream Obscura revision.
        // Values are per process, so one engine process per profile preserves isolation.
        cmd.env("OBSCURA_TIMEZONE", &cfg.fingerprint.timezone);
        if let Some(geo) = &cfg.fingerprint.geolocation {
            cmd.env("OBSCURA_GEOLOCATION", format!("{},{}", geo.latitude, geo.longitude));
        }
        if let Some(seed) = cfg.fingerprint_seed {
            cmd.env("OBSCURA_FINGERPRINT_SEED", seed.to_string());
        }
        if let Some(index) = cfg.obscura_identity_index {
            cmd.env("OBSCURA_PROFILE", index.to_string());
        }
        let child = cmd.spawn()?;
        let pid = child.id();
        self.running.insert(id.clone(), RunningProfile { child, pid });
        Ok(pid)
    }
    pub fn stop(&mut self, id: &ProfileId) -> Result<(), NexusError> {
        let mut p = self.running.remove(id).ok_or(NexusError::NotRunning)?;
        p.child.kill()?; let _ = p.child.wait(); Ok(())
    }
    pub fn running_ids(&mut self) -> Vec<ProfileId> {
        let ids: Vec<_> = self.running.keys().cloned().collect();
        ids.into_iter().filter(|id| self.is_running(id)).collect()
    }
}
