# NEXUS Browser 0.6.0

A local profile manager and control plane for the Obscura headless agent
browser, built Alpine/musl-first.

- `engine/` — pinned Obscura source bootstrap, static musl build, Dockerfiles, engine docs
- `control/` — **canonical control plane** (Python 3.10+, standard library only): profiles, process supervision, loopback API, CDP tab listing
- `ui/` — dashboard served by the control plane
- `crates/` — Rust 0.4 control-plane experiment, **frozen** (see `crates/README.md`)
- `docs/` — architecture, API, operations, security, verified engine flags
- `.github/workflows/` — control-plane tests + smoke, static musl engine build, frozen-crates check

## Status

- Control plane: working and tested (13 unit tests, CLI and server smoke tests).
- Engine: not yet compiled for this project. The build is now wired to the real
  upstream features and to rusty_v8's published musl static libs; the first
  successful build (CI `engine-static-musl`, or locally on Alpine) is the next milestone.
- Engine flags: every launch flag/env var NEXUS uses is verified against the
  pinned Obscura source. See `docs/ENGINE-FLAGS.md`.

## 1. Build the engine (Alpine, x86_64 or aarch64)

```sh
cd engine
./scripts/minis-setup.sh            # apk deps + stable musl Rust via rustup
./scripts/bootstrap-engine.sh       # clone Obscura at the pinned SHA
CARGO_BUILD_JOBS=1 ./scripts/build-engine.sh   # builds obscura + obscura-worker, then verifies
```

Allow ~5 GB disk. Use `CARGO_BUILD_JOBS=1` on small containers. Copy
`obscura` and `obscura-worker` together (the worker must sit next to `obscura`).

## 2. Run the control plane

```sh
apk add --no-cache python3
cd control
python3 nexusctl.py init
export NEXUS_ENGINE=/path/to/engine/vendor/obscura/target/release/obscura   # or set engine.executable in ~/.nexus-browser/config.json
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
