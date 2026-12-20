# NEXUS roadmap

## Stage 0 — pinned engine + build contract
- Full upstream checkout at immutable SHA.
- Alpine/musl x86_64 and aarch64 build pipelines.
- glibc portability, binary checks, secure profile directories and runtime facade.

## Stage 1 — native Alpine proof
- Build inside Minis Alpine.
- Capture compiler/toolchain versions, build logs, binary interpreter, linked libraries and smoke-test output.
- Resolve any V8/BoringSSL/musl-specific build failures.

## Stage 2 — NEXUS Rust product crates
- `nexus-core`, `nexus-profile`, `nexus-supervisor`.
- No browser API assumptions: consume verified upstream process/CLI/CDP contracts.
- Structured diagnostics and deterministic local fixtures.

## Stage 3 — control plane + Shield
- Local authenticated control API, session registry, health/readiness and event stream.
- Human verification handoff and site-authorized test adapters.

## Stage 4 — agent integrations
- CDP/Puppeteer/Playwright contract suite.
- MCP tool discovery and permission boundaries.
- Accessibility tree and robust snapshot/locator workflows where upstream supports them.

## Stage 5 — browser shell
- Tabs, omnibox, history, bookmarks, downloads, profile picker, permissions, DevTools and accessibility inspector.
- Desktop first; mobile companion clients initially.

## Stage 6 — standards, performance and releases
- WPT subtest reporting, real-world render corpus, Speedometer/JetStream where comparable.
- Memory, cold-start, warm-start, tab scaling and workflow reliability.
- Signed release artifacts and SBOM.

> Note (2026-12-20): the 0.4 Rust crates named above were removed from the repo. The control plane lives in Python under `control/`.
