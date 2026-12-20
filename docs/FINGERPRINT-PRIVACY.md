# Location and fingerprint settings — pinned engine mapping

The pinned Obscura revision documents these process-level controls:
- `OBSCURA_TIMEZONE`: V8/ICU timezone.
- `OBSCURA_GEOLOCATION`: `latitude,longitude` exposed by its geolocation shim.
- `OBSCURA_PROFILE`: stable built-in identity pool index, preserving platform/UA metadata within the selected profile.
- `OBSCURA_FINGERPRINT_SEED`: reproducible JavaScript fingerprint values across pages, frames, workers and restarts.
- `OBSCURA_PROXY`: profile's network proxy for `serve` and workers.
- `--storage-dir` / `OBSCURA_STORAGE_DIR`: persistent browser profile storage.

NEXUS now maps timezone, geolocation, seed, identity index and proxy into the child process environment. Each profile must run in its own engine process because these settings are process-wide. A separate profile directory is passed as the storage root.

## Independent controls
- **Proxy egress:** changes public network route/IP. It is not equivalent to browser geolocation.
- **Timezone:** changes the timezone exposed to page JavaScript.
- **Locale / languages:** applied per tab over CDP when NEXUS opens or drives the tab: `Emulation.setLocaleOverride` (Intl/navigator.language) and `Emulation.setUserAgentOverride` with an Accept-Language q-list built from `languages`.
- **Geolocation:** controls the coordinates returned by the upstream geolocation shim. Site permission behavior must be verified separately.
- **Viewport/device scale:** applied per tab with `Emulation.setDeviceMetricsOverride` (width, height, device_scale_factor, mobile). Color scheme and reduced motion use `Emulation.setEmulatedMedia`.
- **Headless signals:** `--stealth` (profile `stealth: true`) keeps `navigator.webdriver === false`, real plugin lists and a consistent UA/client-hint/platform identity (upstream obscura-js tests). Pair it with a matching `platform`, `timezone`, `language` and proxy region so surfaces agree.
- **Fingerprint seed and identity index:** stable, repeatable values. Avoid random-per-navigation mutation.

## Explicitly not claimed
The pinned upstream does not make every fingerprint surface configurable through these environment variables. Canvas/WebGL/audio/font/WebRTC and arbitrary operating-system emulation require separate audited capabilities. The profile UI must show `configured`, `applied`, `unsupported`, or `unverified` rather than pretending all settings took effect.

NEXUS does not use fingerprint manipulation to bypass CAPTCHAs, bans, rate limits or a site's access controls. Use custom profiles for owned-site QA, localization, privacy testing and authorized multi-session work.
