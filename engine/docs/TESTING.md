# NEXUS verification gates

## Build
- Alpine/musl x86_64 and aarch64: mandatory.
- Debian/Ubuntu glibc: portability.
- macOS: portability.
- Runtime container smoke tests.
- Verify ELF interpreter and architecture; do not swallow linkage errors.

## Engine tests
Use the upstream's prescribed process-isolated test runner (`cargo nextest`) for runtime tests. The exact workspace test commands should be read from the pinned upstream docs before adding them to NEXUS CI.

## Browser behavior
- Navigation, lifecycle and script deadlines.
- DOM, CSS layout, screenshots and PDF.
- Cookies and persistent storage.
- Frames, shadow DOM and request interception where implemented upstream.
- CDP and MCP integration.
- Agent workflow pause/resume.

## Standards and performance
- WPT: report subtest pass rates by suite, not a fabricated single compatibility score.
- Measure cold/warm startup, idle/active memory, per-tab memory, navigation latency and large-response streaming.
- Compare Speedometer/JetStream only where the engine exposes equivalent capabilities.
- Never claim Safari/Chromium parity without measured evidence.
