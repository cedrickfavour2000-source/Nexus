# NEXUS Shield: challenge-aware workflow

Shield is not a CAPTCHA solver and must not defeat third-party access controls.

## Supported lifecycle

`normal -> challenge_detected -> awaiting_human -> site_completion_verified -> resumed`

- Detect visible challenge/verification interstitials and classify only what can be reliably observed.
- Pause automation and preserve the current page/session.
- Notify a human with the URL, screenshot/snapshot, provider label when known, and safe next action.
- Resume only after the site itself reports completion or a trusted site-owned staging adapter confirms it.
- Log state transitions without recording challenge tokens or sensitive form contents.

## Allowed test integrations

Use provider-issued test keys, localhost fixtures, or a site's own staging challenge adapter. Do not harvest, replay, broker, outsource, or bypass challenge tokens; do not use stealth as an access-control evasion mechanism.
