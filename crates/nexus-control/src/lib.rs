//! Stable JSON request/response protocol for a local control socket.
//! Transport binding (Unix socket / named pipe / loopback HTTP) is kept separate.
use nexus_core::{NexusError, ProfileId, ProfileSummary};
use nexus_profile::{FingerprintProfile, ProfileConfig, ProfileStore};
use serde::{Deserialize, Serialize};

#[derive(Debug, Deserialize)]
#[serde(tag="op", rename_all="snake_case")]
pub enum Request {
    ListProfiles,
    CreateProfile { name: String, fingerprint: Option<FingerprintProfile> },
    GetProfile { id: ProfileId },
    DeleteProfile { id: ProfileId },
}
#[derive(Debug, Serialize)]
#[serde(tag="status", content="data", rename_all="snake_case")]
pub enum Response {
    Ok(serde_json::Value),
    Error(String),
}
pub fn dispatch(store: &ProfileStore, request: Request) -> Response {
    let result: Result<serde_json::Value, NexusError> = (|| match request {
        Request::ListProfiles => Ok(serde_json::to_value(store.list()?)?),
        Request::CreateProfile{name,fingerprint} => Ok(serde_json::to_value(store.create(&name, fingerprint.unwrap_or_default())?)?),
        Request::GetProfile{id} => Ok(serde_json::to_value(store.get(&id)?)?),
        Request::DeleteProfile{id} => { store.delete(&id)?; Ok(serde_json::json!({"deleted":true})) },
    })();
    match result { Ok(v)=>Response::Ok(v), Err(e)=>Response::Error(e.to_string()) }
}
