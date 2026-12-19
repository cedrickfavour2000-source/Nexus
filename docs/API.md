# Local API (0.6.0)

Base URL: `http://127.0.0.1:8765`. Every `/api/*` route requires
`Authorization: Bearer <control.token>`. Loopback only.

- `GET /api/health` — `{ok, version, engine_configured}`
- `GET /api/state` — profiles (with status, PID, uptime, `engine_settings`; CDP tokens redacted) and config
- `GET /api/profiles/{id}`
- `GET /api/profiles/{id}/logs`
- `GET /api/profiles/{id}/engine` — exact launch args, env (secrets masked), applied vs stored-only settings
- `GET /api/profiles/{id}/tabs` — running profiles only; read-only list of CDP targets from the engine's `/json/list` `{cdp_port, tabs:[{id,type,title,url,webSocketDebuggerUrl}]}`; 502 if the engine's CDP port is unreachable
- `POST /api/profiles` — `{name, fingerprint?, proxy?, tags?, startup_urls?, notes?, stealth?}`
- `PATCH /api/profiles/{id}` — partial update; `id`, `created_at`, `cdp_port`, `cdp_token` are immutable
- `DELETE /api/profiles/{id}` — stopped profiles only
- `POST /api/profiles/{id}/start` | `/stop` | `/clone {name}` | `/export`
- `POST /api/import` — `{archive_base64, name?}`

Fingerprint fields: `timezone`, `geolocation {latitude, longitude}`, `seed` (u32),
`identity_index`, `user_agent`, `platform` (windows|macos|linux|host),
plus stored-only `language`, `languages`, `viewport`, `color_scheme`,
`reduced_motion`, `hardware_concurrency`, `device_memory_gb`.

Opening/closing tabs is not an API route: Obscura has no `/json/new` or
`/json/close`, and pages live inside a CDP connection. Use your agent's CDP
connection for that (see docs/ENGINE-FLAGS.md).
