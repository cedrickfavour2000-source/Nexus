# NEXUS Challenge Engine v0.2.1

A standalone Rust crate for challenge taxonomy, heuristic provider detection, authorized verification routing, deterministic puzzle fixtures, and workflow continuity.

## Implemented in v0.2

- Expanded taxonomy: checkbox, invisible, risk score, image selection, interactive puzzle, slider, object rotation/matching, text/audio recognition, interactive sequence, proof-of-work, behavioral verification, managed interstitial, unknown.
- Provider signatures for reCAPTCHA, Turnstile, hCaptcha, Arkose/FunCaptcha, GeeTest, AWS WAF, and generic host-signalled challenges.
- `detect_all()` returns all matches rather than only the strongest signal.
- Exact-origin allowlisting for verification adapters.
- `AuthorizedVerifier` production extension point and test-only verifier.
- Deterministic fixture puzzle solver for eight synthetic puzzle families.
- Explicit scope guard: fixture solver refuses `ThirdPartyLiveChallenge`.
- Workflow checkpoint and event models retained.

## Important capability boundary

The fixture solver tests NEXUS's internal puzzle-adapter plumbing against synthetic, deterministic fixtures. It is not an image/CAPTCHA solver for live third-party challenge pages and does not bypass their protections. The crate does not claim universal CAPTCHA solving.

For applications you own, use provider-issued test credentials and official server-side verification. Keep secrets in a trusted service, never in Chromium or this crate. Tokens are short-lived and single-use; validate hostname/action and reject replay.

## Provider test references

- Cloudflare Turnstile testing keys and Siteverify: https://developers.cloudflare.com/turnstile/troubleshooting/testing/
- Turnstile server-side validation: https://developers.cloudflare.com/turnstile/get-started/server-side-validation/
- hCaptcha test keys and Siteverify: https://docs.hcaptcha.com/
- Google reCAPTCHA testing guidance: https://developers.google.com/recaptcha/docs/faq

## Add to NEXUS workspace

```toml
[dependencies]
nexus-challenge-engine = { path = "../nexus-challenge-engine" }
```

## Host integration

Populate `PageSnapshot` from NEXUS's existing CDP/supervisor layer. `selectors` and `resource_urls` should be normalized, non-secret observations. Use `detect_all()` where multiple widgets/frames can coexist. Store workflow checkpoints in the control plane (`control/`); do not put tokens or answers in checkpoint metadata.

## Production verifier

Implement `AuthorizedVerifier` in a trusted backend/service. It must call the provider's official verification endpoint, keep secrets server-side, validate expected hostname/action, enforce expiry and single-use semantics, and bind results to idempotency keys. Register only for exact origins NEXUS is authorized to automate.

## 0.2.1 hardening (inside NEXUS)

- Compiles on Rust 1.89+ (MSRV pinned; uuid 1.29 needs 1.89). Clippy clean with `-D warnings`, `cargo fmt` clean, `#![forbid(unsafe_code)]`, all public items documented.
- `unwrap`/`expect`/`panic` are denied by lint in library and CLI code.
- `ChallengeConfig`: defaults, then a JSON file, then env vars. Unknown fields and bad values are rejected with `ConfigError`.

| Variable | Meaning |
|---|---|
| `NEXUS_CHALLENGE_CONFIG` | JSON config path |
| `NEXUS_CHALLENGE_MIN_CONFIDENCE` | 0.0 to 1.0 (default 0.45) |
| `NEXUS_CHALLENGE_GENERIC_SIGNALS` | true/false (default true) |
| `NEXUS_CHALLENGE_AUTHORIZED_ORIGINS` | comma-separated exact origins you own (default none) |
| `NEXUS_CHALLENGE_ALLOW_TEST_VERIFIERS` | true/false (default false) |
| `RUST_LOG` | tracing filter for the CLI, logs on stderr (default `warn`) |

- `tracing` events: `debug` per detection (provider, kind, confidence, evidence), `trace` for clean pages.
- Scope guards are unchanged: exact-origin allowlist, test-only verifiers off by default, fixture solver refuses `ThirdPartyLiveChallenge`.

## CLI: `nexus-challenge`

```sh
nexus-challenge detect [--config FILE] < page-snapshot.json   # exit 0 clear, 3 human_needed, 2 error
nexus-challenge selectors                                      # selector needles for the page probe
```

Output: `{"challenge":true,"status":"human_needed","detections":[...]}`. It never solves anything.

## How NEXUS uses it

`control/nexusagent.py` (Shield) runs a read-only page probe after every page-changing MCP call, builds a `PageSnapshot` (matched registry selectors, loaded resources, frame URLs, origin) and pipes it to `nexus-challenge detect` (`detect_all()`). Any detection pauses the session and returns `status: human_needed` with a screenshot. A person completes the check; `nexusagent resume --reload` confirms it is gone. If the binary is missing, Shield falls back to its built-in JS heuristic. The binary is found via `$NEXUS_CHALLENGE_BIN`, next to `obscura`, or on `PATH`.

## Test

```bash
cargo fmt -p nexus-challenge-engine --check
cargo clippy -p nexus-challenge-engine --all-targets -- -D warnings
cargo test -p nexus-challenge-engine        # 14 tests + doctest
```
