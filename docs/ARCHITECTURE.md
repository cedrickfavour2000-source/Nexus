# Architecture (0.7.0)

```text
Dashboard (ui/index.html)
     │ HTTP + bearer token, 127.0.0.1 only
     ▼
control/nexus/server.py ── store.py   atomic JSON, one directory per profile
     │                  ── engine.py  profile settings → verified Obscura flags/env
     │                  ── cdp.py     persistent CDP WebSocket per profile (tabs)
     ▼  one process per profile
obscura serve --port <p> --storage-dir <profile>/Default   (OBSCURA_CDP_TOKEN per profile)
     ▲
     └── your agent (Puppeteer / Playwright connectOverCDP) opens and drives tabs
```

Python in `control/` is the only control plane. `crates/` is frozen.
`engine/` builds the pinned Obscura as static musl binaries.
