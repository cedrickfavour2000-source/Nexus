# Migration: 0.5 → 0.6.0

- Layout flattened: `engine/`, `control/`, `ui/`, `crates/`, `docs/`. The `foundations/` tree is gone.
- `nexus.py` renamed to `control/nexusctl.py`. The old name sat next to the `nexus/` package, so Python imported the script instead of the package and `init`, `serve` and the tests all crashed.
- One version: 0.6.0 everywhere.
- Default engine config now uses real Obscura flags (docs/ENGINE-FLAGS.md). Regenerate an old `config.json`.
- Profiles gain `cdp_port`, `cdp_token`, `stealth` (added automatically on first read).
- Proxy now reaches the engine via `OBSCURA_PROXY` (0.5 set `NEXUS_PROFILE_PROXY`, which Obscura never read).
- New routes: `/api/profiles/{id}/engine`, `/api/profiles/{id}/tabs`. Dashboard gains Engine and Tabs buttons, stealth, UA and platform fields.
- Token file is now created 0600 atomically.
- Build: builds `obscura` and `obscura-worker`, `--locked`, static musl; verify-binary fails on glibc binaries on Alpine.
