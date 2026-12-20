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

## Screenshot / CPU portability (2026-12-20)

`browser_screenshot` and `obscura fetch --screenshot` died with `Illegal instruction`
on the Minis aarch64 environment (emulated generic ARMv8, cpuinfo features:
`fp asimd evtstrm aes pmull atomics`). A full disassembly of the 0.6.0 aarch64
binary showed exactly one instruction class outside that list: the ARMv8 CRC32
instructions in `crc32fast`, which the `png` encoder calls for every chunk. Only
screenshots encode PNGs, which is why everything else worked.

Fix: `engine/patches/crc32fast` (applied by `build-engine.sh` as a
`[patch.crates-io]`) only uses hardware CRC when the HWCAP probe **and**
`/proc/cpuinfo` both list `crc32`, and never when `NEXUS_NO_HW_CRC=1`.
CI now takes a screenshot with both paths and checks the PNGs are identical.

Diagnose a device: `sh engine/scripts/cpu-check.sh`.
