# NEXUS Browser 0.7.0

A local profile manager and control plane for the Obscura headless agent
browser, built Alpine/musl-first.

- `engine/` — pinned Obscura source bootstrap, static musl build, Dockerfiles, engine docs
- `control/` — **canonical control plane** (Python 3.10+, standard library only): profiles, process supervision, loopback API, persistent CDP tab control
- `ui/` — dashboard served by the control plane
- `crates/` — Rust 0.4 control-plane experiment, **frozen** (see `crates/README.md`)
- `docs/` — architecture, API, operations, security, verified engine flags
- `.github/workflows/` — control-plane tests + smoke, static musl engine build, frozen-crates check

## Status

- Control plane: working and tested (unit tests with a fake CDP engine, CLI and server smoke tests in CI).
- Engine: **built.** CI `engine-static-musl` compiles Obscura (pinned d72fb833, features
  `render,stealth`) on Alpine 3.23 x86_64 and smoke-tests `serve` + authenticated
  `/json/version`. GitHub Release `nexus-engine-v0.6.0-musl` has a **fully static**
  build (`obscura-x86_64-linux-musl-static.tar.gz`, no dependencies, any x86_64 Linux)
  and a dynamic-musl fallback (needs `apk add libgcc libstdc++`). x86_64 only for now.
- Tabs (new in 0.7): NEXUS keeps one persistent CDP WebSocket per running profile, so
  tabs opened from the dashboard/API stay alive. See "Tabs" below.
- Engine flags: every launch flag/env var NEXUS uses is verified against the
  pinned Obscura source. See `docs/ENGINE-FLAGS.md`.

## 0. Or just download the engine

```sh
apk add --no-cache curl
curl -LO https://github.com/cedrickfavour2000-source/Nexus/releases/download/nexus-engine-v0.6.0-musl/obscura-x86_64-linux-musl-static.tar.gz
tar xzf obscura-x86_64-linux-musl-static.tar.gz
export NEXUS_ENGINE="$PWD/obscura-x86_64-linux-musl-static/obscura"   # keep obscura-worker next to it
```

## 1. Build the engine (Alpine, x86_64 or aarch64)

```sh
cd engine
./scripts/minis-setup.sh            # apk deps + stable musl Rust via rustup
./scripts/bootstrap-engine.sh       # clone Obscura at the pinned SHA
CARGO_BUILD_JOBS=1 ./scripts/build-engine.sh   # dynamic musl; NEXUS_STATIC=1 for a fully static build
```

Allow ~5 GB disk. Use `CARGO_BUILD_JOBS=1` on small containers. Copy
`obscura` and `obscura-worker` together (the worker must sit next to `obscura`). Build output is copied to `engine/dist/`.

## 2. Run the control plane

```sh
apk add --no-cache python3
cd control
python3 nexusctl.py init
export NEXUS_ENGINE=/path/to/engine/dist/obscura   # or set engine.executable in ~/.nexus-browser/config.json
python3 nexusctl.py serve           # or ../scripts/run.sh
```

Open `http://127.0.0.1:8765` and paste the token from `~/.nexus-browser/control.token`.

The default engine config launches each profile as
`obscura serve --host 127.0.0.1 --port <profile port> --storage-dir <profile>/Default --quiet`,
with its own CDP port (from 9300 up) and its own CDP bearer token.

## 3. Drive a profile from your agent

```js
const browser = await puppeteer.connect({
  browserURL: "http://127.0.0.1:9300",
  headers: { Authorization: "Bearer <profile cdp_token>" },
});
```

`python3 nexusctl.py engine <profile-id>` prints the exact launch plan and which
settings are applied vs stored only.

## Tabs (0.7)

Obscura ties pages to the CDP connection that created them. NEXUS therefore
holds **one persistent WebSocket per running profile** (stdlib client, profile
Bearer token) and routes tab actions through it:

- dashboard: **Tabs** on a running profile → open URL, Switch, Go to…, Reload, Close
- API: `GET/POST /api/profiles/{id}/tabs`, `POST /api/profiles/{id}/tabs/{tab}/close|activate|reload|navigate`

Tabs live until you close them or stop the profile. If the connection drops,
NEXUS reconnects on the next call; tabs owned by the dropped connection are
gone (engine behaviour). Tabs opened by your own agent's CDP connection belong
to that connection and are not listed here. `Target.activateTarget` is accepted
by Obscura but is a no-op in a headless engine.

## What is applied vs stored

Applied by the engine: storage, CDP port/token, timezone, geolocation,
fingerprint seed, identity index, User-Agent, stealth, platform, proxy.
Stored only (no upstream flag): locale/languages, viewport, color scheme,
reduced motion, hardware concurrency, device memory.

## Tests

```sh
cd control && python3 -m unittest discover -s tests -v
```

## Security

Loopback-only API with a random bearer token (file created 0600 atomically).
Each profile's CDP port is bound to 127.0.0.1 and requires its own token.
No CAPTCHA solving or access-control bypass. See `docs/SECURITY.md`.

License: NEXUS code MIT; Obscura is Apache-2.0 (see `LICENSE`).

## Agents: persistent session + Shield (0.8)

`control/nexusagent.py` keeps **one** `obscura mcp --http` process alive so
multi-step agent flows keep page state and snapshot refs between calls:

```sh
python3 control/nexusagent.py start --stealth            # loopback, random bearer token
python3 control/nexusagent.py call browser_navigate '{"url":"https://example.com"}'
python3 control/nexusagent.py call browser_snapshot
python3 control/nexusagent.py call browser_click '{"ref":"e3"}'
python3 control/nexusagent.py call browser_screenshot     # PNG saved to ~/.nexus/agent/
python3 control/nexusagent.py stop
```

**Shield** (engine/docs/SHIELD.md): after any page-changing call it checks for a
visible CAPTCHA / "verify you are human" page. It never solves it. It pauses,
saves a screenshot and returns `{"status":"human_needed", "provider", "url", "screenshot"}`
(exit code 3). Action tools are refused while paused. A person completes the check,
then `nexusagent resume --reload` verifies the site no longer shows it and unpauses.

Profiles: language, languages, viewport, color scheme and reduced motion are now
applied per tab over CDP (see docs/FINGERPRINT-PRIVACY.md).

Screenshots on emulated ARM (Minis): fixed in the 0.8 engine build. Check a device
with `sh engine/scripts/cpu-check.sh`.

## Challenge engine (0.8)

`crates/nexus-challenge-engine` (v0.2.1) does provider detection (`detect_all()`)
for reCAPTCHA, Turnstile, hCaptcha, Arkose, GeeTest, AWS WAF and generic signals.
Shield calls its `nexus-challenge` CLI after each page change; any hit means
`human_needed` + screenshot. It ships in the aarch64 static release next to `obscura`.
Verification is only for exact origins you own; puzzle code is fixtures-only.
