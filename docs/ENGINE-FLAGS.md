# Engine flags — verified against pinned Obscura

Upstream: https://github.com/h4ckf0r0day/obscura
Pinned ref: `d72fb83335a206f74f59b50677bbd98b768c837a` (committed 2026-12-17), from `engine/upstream.lock`.
All file/line references are at that ref.

## Default launch (per profile)

```
obscura serve --host 127.0.0.1 --port {cdp_port} --storage-dir {profile_dir}/Default --quiet
```

| Flag | Source |
|---|---|
| `serve` subcommand | `crates/obscura-cli/src/main.rs` `enum Command` → `Serve` (~line 93) |
| `--port` (default 9222) | main.rs ~94 |
| `--host` (default 127.0.0.1) | main.rs ~101 |
| `--storage-dir` (cookies + localStorage) | main.rs ~154 (serve), also top-level ~62; merged by `merge_storage_dir` ~551 |
| `--quiet` | main.rs ~163 |

## Profile setting → engine mapping (APPLIED)

| NEXUS setting | Engine input | Source |
|---|---|---|
| storage | `--storage-dir` | main.rs ~154 |
| CDP port | `--port` | main.rs ~94 |
| CDP auth | env `OBSCURA_CDP_TOKEN` (≥32 bytes, `Authorization: Bearer`) | `crates/obscura-cdp/src/server.rs` `control_token_from_env` ~70, `bearer_authorized` ~98 |
| timezone | env `OBSCURA_TIMEZONE` (copied to `TZ` before V8 starts) | main.rs ~663 |
| geolocation | env `OBSCURA_GEOLOCATION="lat,lon"` | `crates/obscura-browser/src/page.rs` `env_geolocation` ~21 |
| fingerprint seed | env `OBSCURA_FINGERPRINT_SEED` (u32) | `crates/obscura-js/src/ops.rs` `op_fingerprint_seed` ~4195 |
| identity index | env `OBSCURA_PROFILE` (index into built-in browser profiles; list with `obscura identity profiles`) | `crates/obscura-browser/src/profiles.rs` `select_profile` ~77 |
| User-Agent | `--user-agent` | main.rs ~107 (serve), global ~58 |
| stealth | `--stealth` (global) | main.rs ~40 |
| platform | `--platform windows\|macos\|linux\|host` (global; no effect without the `stealth` build feature) | main.rs ~47 |
| proxy | env `OBSCURA_PROXY` (fallback when no `--proxy`; keeps credentials off argv) | main.rs ~769 |

The same env vars are what upstream's own `obscura identity` feature sets
(`apply_identity`, main.rs ~398), which is a second confirmation of the contract.

## Stored only (CONFIGURED, not applied)

No CLI flag or env var exists at the pinned ref for:

- language / languages (no locale or Accept-Language flag)
- viewport (no window-size flag; `OBSCURA_SHOT_W/H` only size screenshots)
- color scheme, reduced motion (set per page through CDP `Emulation.*` by your agent)
- hardware concurrency, device memory

The dashboard and `GET /api/profiles/{id}/engine` label these "stored only".

## CDP surface NEXUS uses

`crates/obscura-cdp/src/server.rs` discovery routing (~1226): only
`/json`, `/json/list`, `/json/version`, `/json/protocol`.
There is **no** `/json/new`, `/json/close` or `/json/activate`
(`/json/list-extra` etc. are tested to 404, ~3410).

`Target.createTarget`, `Target.closeTarget`, `Target.getTargets` and a no-op
`Target.activateTarget` exist over the WebSocket
(`crates/obscura-cdp/src/domains/target.rs` ~47, ~65, ~219, ~248), but each CDP
connection has its own pages and V8 isolates (serve `--max-connections` doc,
main.rs ~113). Since 0.7.0 NEXUS keeps one persistent WebSocket to `/devtools/browser` per
running profile, so tabs it opens stay alive. Navigate/reload go through a flat
session from `Target.attachToTarget {flatten:true}` (tested upstream, server.rs
~3265) to `Page.navigate` / `Page.reload` (`domains/page.rs` ~1508, ~1515).
Agents can still use their own connection (Puppeteer `connect`, Playwright
`connectOverCDP`, header `Authorization: Bearer <profile cdp_token>`); tabs they
open belong to their connection.

## Build features

`crates/obscura-cli/Cargo.toml` `[features]`: `render`, `stealth`,
`native-webgl`, `webdriver`. NEXUS builds `render,stealth` (override with
`NEXUS_ENGINE_FEATURES`). Binaries: `obscura` and `obscura-worker`; the worker
must sit next to `obscura` (main.rs ~2393 uses `current_exe()`'s directory).
