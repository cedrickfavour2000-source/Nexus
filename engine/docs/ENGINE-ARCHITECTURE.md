# NEXUS architecture

## Layers

1. **Engine (vendored full checkout):** upstream Obscura source pinned by SHA. No local fork modifications are applied until a change is backed by an upstream API/code audit and regression test.
2. **Distribution/build:** pinned source bootstrap, musl/glibc toolchains, native dependencies, reproducible CI and OCI images.
3. **Runtime policy:** isolated profile paths, restrictive permissions, secure CDP defaults, explicit private-network opt-in and diagnostics.
4. **NEXUS control plane (next implementation layer):** typed session/profile lifecycle, process supervision, health/readiness, policy evaluation, structured events, audit trail and human handoff.
5. **Browser shell (later):** tabs, navigation, downloads, bookmarks, history, permissions, DevTools and accessibility inspection.

## Why we do not patch engine internals blindly

Obscura already has a multi-crate Rust workspace and V8 has process/isolate constraints. Guessing public Rust types or mutating the upstream API from a thin partial view is likely to create a broken fork. The first integration keeps the upstream intact and makes the product layer testable independently.

## Planned NEXUS crates

- `nexus-core`: domain types, errors, policy and capability model.
- `nexus-profile`: profile metadata, storage roots, permissions and lifecycle.
- `nexus-supervisor`: engine process lifecycle, readiness, shutdown and resource limits.
- `nexus-control`: local authenticated control API and event stream.
- `nexus-shield`: challenge-state machine and human approval handoff.
- `nexus-compat`: Puppeteer/Playwright/CDP compatibility fixtures and conformance reporting.

These crates are introduced in dependency order after the pinned engine's actual CLI and CDP surface are verified. They must not invent a second browser runtime.

> Note (2026-12-20): the 0.4 Rust crates named above were removed from the repo. The control plane lives in Python under `control/`.
