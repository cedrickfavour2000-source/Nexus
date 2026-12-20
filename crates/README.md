# crates/

Rust workspace for NEXUS. Currently holds one crate:

- `nexus-challenge-engine` — challenge/CAPTCHA detection, authorized verification and workflow checkpoints (built and tested by `challenge-engine.yml`).

The old 0.4 Rust control-plane crates (nexus-core, nexus-profile, nexus-supervisor,
nexus-control, nexus-shield, nexus-compat) were removed on 2026-12-20. They were
frozen, unused and no longer compiled. The canonical control plane is the Python
service in `control/`.
