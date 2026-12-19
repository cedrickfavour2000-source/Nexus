# Operations

## Engine configuration
`~/.nexus-browser/config.json` → `engine`:
- `executable`: path to `obscura` (or export `NEXUS_ENGINE`). `obscura-worker` must be in the same directory.
- `args`: default `["serve","--host","127.0.0.1","--port","{cdp_port}","--storage-dir","{storage_dir}","--quiet"]`.
  Placeholders: `{cdp_port}`, `{storage_dir}` (= `<profile>/Default`), `{profile_dir}`.
- `environment`: extra env for every profile.
Profile `engine_args` / `engine_environment` are appended/overlaid. Mapped settings
(timezone, UA, stealth, proxy, ...) are added automatically; see docs/ENGINE-FLAGS.md.

Upgrading from 0.5: existing profiles get a CDP port, CDP token and `stealth:false`
the first time they are read. Replace an old config's placeholder `args` with the
new default (delete `config.json` and run `nexusctl.py init` to regenerate it).

## Proxy credentials
Never put passwords in JSON. Set `proxy.username_env` / `proxy.password_env` to
environment variable names. NEXUS passes the URL via `OBSCURA_PROXY`, not argv.

## CLI
`python3 nexusctl.py [--root DIR] init | serve [--port N] | list | create NAME | delete ID | engine ID | config`

## Backups
Export from the dashboard, or archive `profiles/` with the profiles stopped.
Exports drop Cache, Logs and the profile's CDP token. Treat exports as sensitive.

## Resource planning
One engine process per running profile. Measure RSS/CPU on the target device.

## Troubleshooting
- `engine executable is not configured`: set `engine.executable` or `NEXUS_ENGINE`.
- Profile exits immediately: check Logs. "cannot execute: required file not found" on Alpine means a glibc binary; rebuild with `engine/scripts/build-engine.sh`.
- Tabs returns 502: the engine has not finished starting, or crashed (check Logs).
- `401 unauthorized`: paste the current `control.token`. To rotate it, stop NEXUS, delete `control.token`, restart.
