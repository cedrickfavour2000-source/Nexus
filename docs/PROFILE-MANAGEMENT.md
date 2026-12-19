# NEXUS independent profiles

NEXUS profiles are separate browser identities and storage boundaries, not merely named windows.

## Per-profile data boundary

Each profile receives a UUID-backed directory with:
- browser storage (`Default/`): cookies, local storage, IndexedDB and engine-managed state;
- cache;
- downloads;
- extensions;
- logs;
- snapshots;
- independent profile configuration.

Profile directories are mode 0700 on Unix. A profile's cookies and local storage are credentials and must be treated as secrets. Never copy them into diagnostic bundles by default.

## Profile settings

`FingerprintProfile` records:
- native / consistent-privacy / custom-research mode;
- language and language list;
- timezone;
- optional geolocation and accuracy;
- viewport and device scale;
- color scheme and reduced-motion preference;
- optional user-agent/platform and coarse hardware values.

The profile model is deliberately deterministic. It does not rotate random values per request or attempt to defeat bot detection. Apply values only through engine-supported APIs after verifying the pinned upstream's actual command/CDP support. Custom research mode is intended for owned-site QA, localization, accessibility and compatibility testing.

## Concurrent sessions and tabs

The storage model permits many independent profiles. The supervisor is designed to run one engine process per profile, which gives strong separation and allows concurrent sessions. Each engine instance can own multiple tabs if supported by the upstream engine. The practical tab count is limited by memory, CPU, renderer behavior and upstream session support; NEXUS must not promise an unlimited number.

Recommended first-run default: one engine process per profile; cap concurrent profiles based on measured memory. A future resource manager should expose configurable soft/hard limits and backpressure.

## Proxy and location

Proxy configuration is per profile and credentials are injected through environment-variable references, not stored in plaintext config. Geolocation and timezone are profile settings, but actual network egress location comes from the proxy/VPN route. These are separate controls and must be clearly shown as such.

## Fingerprint privacy

NEXUS offers consistent privacy settings and explicit research overrides. A coherent profile should not randomly mutate fingerprint properties between requests. The engine may not expose every setting yet; unsupported fields remain configuration metadata until implemented and tested. NEXUS does not use fingerprint spoofing to bypass CAPTCHAs, bans, rate limits or a site's access controls.

## Profile lifecycle

Create -> configure -> start -> open tabs -> stop -> export/import (future) -> delete.
Deletion must require explicit confirmation in the eventual GUI and should warn that it removes cookies and site sessions.


## Verified upstream runtime mapping

The pinned upstream revision documents `OBSCURA_TIMEZONE`, `OBSCURA_GEOLOCATION`, `OBSCURA_PROFILE`, `OBSCURA_FINGERPRINT_SEED`, `OBSCURA_PROXY` and persistent `--storage-dir`. NEXUS supervisor now applies these per child process. Therefore each independent profile runs as a separate engine process; the process can host multiple tabs/sessions through its CDP endpoint. Actual tab ceilings are determined by measured engine memory and runtime behavior, not an arbitrary unlimited promise.

Language, viewport and device scale are currently stored in profile metadata pending a verified CDP mapping in this pinned revision. Canvas/WebGL/audio/font/WebRTC customization is not claimed unless independently implemented and probed.
