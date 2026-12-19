# NEXUS control plane 0.4

The Rust workspace introduces:
- `nexus-core`: IDs, status and errors.
- `nexus-profile`: profile persistence and isolated directory creation.
- `nexus-supervisor`: one process per profile, lifecycle start/stop.
- `nexus-control`: typed JSON request/response dispatch.
- `nexus-shield`: human-verification state machine.
- `nexus-compat`: compatibility report types.

The transport listener and engine-specific command argument mapping are intentionally not enabled until the pinned Obscura CLI flags and CDP surface have been revalidated. This prevents an insecure or nonfunctional public control API based on guessed flags.
