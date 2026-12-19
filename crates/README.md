# crates/ — FROZEN / EXPERIMENTAL

These Rust crates (nexus-core, nexus-profile, nexus-supervisor, nexus-control,
nexus-shield, nexus-compat) are the 0.4 Rust-native control-plane experiment.

**They are frozen.** The canonical control plane is the Python service in
`control/`. Do not add features here; anything new goes into `control/` first.
Revisit a full Rust port only after the engine is built and the Python control
plane is proven against it. If that port happens, the Python code is deleted at
the same time, so there is only ever one implementation.

Not compiled in this release's packaging environment. CI (`crates.yml`) runs
`cargo test --workspace` on Alpine only when files here change.
