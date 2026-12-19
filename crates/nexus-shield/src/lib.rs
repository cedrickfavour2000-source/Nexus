use serde::{Deserialize, Serialize};
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
#[serde(rename_all="snake_case")]
pub enum ChallengeState { Normal, ChallengeDetected, AwaitingHuman, SiteCompletionVerified, Resumed }
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ChallengeEvent { pub from: ChallengeState, pub to: ChallengeState, pub reason: String, pub timestamp_unix: u64 }
#[derive(Debug, Default)]
pub struct Shield { pub state: Option<ChallengeState>, pub events: Vec<ChallengeEvent> }
impl Shield {
    pub fn transition(&mut self, next: ChallengeState, reason: impl Into<String>, now: u64) -> Result<(), &'static str> {
        use ChallengeState::*;
        let current = self.state.clone().unwrap_or(Normal);
        let valid = matches!((&current,&next),
            (Normal,ChallengeDetected) |
            (ChallengeDetected,AwaitingHuman) |
            (AwaitingHuman,SiteCompletionVerified) |
            (SiteCompletionVerified,Resumed) |
            (_,Normal));
        if !valid { return Err("invalid challenge-state transition"); }
        self.events.push(ChallengeEvent{from:current,to:next.clone(),reason:reason.into(),timestamp_unix:now});
        self.state=Some(next); Ok(())
    }
}
