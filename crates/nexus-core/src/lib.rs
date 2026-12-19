use serde::{Deserialize, Serialize};
use thiserror::Error;
use uuid::Uuid;

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq, Hash)]
#[serde(transparent)]
pub struct ProfileId(pub Uuid);
impl ProfileId { pub fn new() -> Self { Self(Uuid::new_v4()) } }
impl Default for ProfileId { fn default() -> Self { Self::new() } }

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum ProfileStatus { Stopped, Starting, Running, Stopping, Failed }

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ProfileSummary {
    pub id: ProfileId,
    pub name: String,
    pub status: ProfileStatus,
    pub created_at_unix: u64,
}

#[derive(Debug, Error)]
pub enum NexusError {
    #[error("invalid profile name")]
    InvalidProfileName,
    #[error("profile already exists")]
    ProfileExists,
    #[error("profile not found")]
    ProfileNotFound,
    #[error("profile is already running")]
    AlreadyRunning,
    #[error("profile is not running")]
    NotRunning,
    #[error("unsafe path or profile identifier")]
    UnsafePath,
    #[error("I/O error: {0}")]
    Io(#[from] std::io::Error),
    #[error("serialization error: {0}")]
    Json(#[from] serde_json::Error),
}
