# Local API (0.7.0)

Base URL: `http://127.0.0.1:8765`. Every `/api/*` route requires
`Authorization: Bearer <control.token>`. Loopback only.

- `GET /api/health` — `{ok, version, engine_configured}`
- `GET /api/state` — profiles (with status, PID, uptime, `engine_settings`; CDP tokens redacted) and config
- `GET /api/profiles/{id}`
- `GET /api/profiles/{id}/logs`
- `GET /api/profiles/{id}/engine` — exact launch args, env (secrets masked), applied vs stored-only settings
- `GET /api/profiles/{id}/tabs` — running profiles only; tabs held by NEXUS's persistent CDP connection `{cdp_port, connected, tabs:[{id,type,title,url}]}` (via `Target.getTargets`); 502 if the engine's CDP is unreachable
- `POST /api/profiles/{id}/tabs` `{url}` — open a tab (`Target.createTarget`) → `201 {id}`
- `POST /api/profiles/{id}/tabs/{tab}/navigate` `{url}` — `Page.navigate` (via flat session from `Target.attachToTarget`)
- `POST /api/profiles/{id}/tabs/{tab}/reload` — `Page.reload`
- `POST /api/profiles/{id}/tabs/{tab}/activate` — `Target.activateTarget` (no-op in Obscura headless, accepted)
- `POST /api/profiles/{id}/tabs/{tab}/close` — `Target.closeTarget`
- `POST /api/profiles` — `{name, fingerprint?, proxy?, tags?, startup_urls?, notes?, stealth?}`
- `PATCH /api/profiles/{id}` — partial update; `id`, `created_at`, `cdp_port`, `cdp_token` are immutable
- `DELETE /api/profiles/{id}` — stopped profiles only
- `POST /api/profiles/{id}/start` | `/stop` | `/clone {name}` | `/export`
- `POST /api/import` — `{archive_base64, name?}`

Fingerprint fields: `timezone`, `geolocation {latitude, longitude}`, `seed` (u32),
`identity_index`, `user_agent`, `platform` (windows|macos|linux|host),
plus stored-only `language`, `languages`, `viewport`, `color_scheme`,
`reduced_motion`, `hardware_concurrency`, `device_memory_gb`.

Tab routes return 400 if the profile is not running or the engine rejects the
command (e.g. unknown tab id), 404 for unknown actions, 502 if CDP is unreachable.
NEXUS holds one persistent CDP WebSocket per running profile (Obscura pages live
inside the connection that created them); it is closed when the profile stops
and re-opened automatically on the next call after a drop. Sources:
`crates/obscura-cdp/src/domains/target.rs` 47–248, `domains/page.rs` ~1508/1515,
`server.rs` bearer auth ~98.
