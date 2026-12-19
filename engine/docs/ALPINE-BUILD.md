# Alpine/musl build contract

Alpine is the primary target. Do not download an Ubuntu/glibc release binary and copy it into Alpine.

## Supported architecture targets

- `x86_64-unknown-linux-musl`
- `aarch64-unknown-linux-musl`

V8 is linked from rusty_v8 v150.4.0 (pinned in upstream Cargo.lock), which publishes prebuilt release static libraries for x86_64-unknown-linux-musl and aarch64-unknown-linux-musl. There is no musl debug archive, so always build with --release. Other musl architectures are not in this build contract. The build must be validated independently on both architectures.

## Why rustup is used

Alpine's packaged Rust can lag current stable and the upstream's declared compiler needs. `scripts/rust-toolchain.sh` installs/activates current stable rather than silently building with an old compiler. It checks the resulting host triple is musl before allowing an Alpine build.

## Native dependencies

`build-base`, `cmake`, `clang`, `llvm`, `llvm-dev`, `libclang`, `libclang-dev`, `musl-dev`, `linux-headers`, `pkgconf`, `python3`, `perl`, `curl`, `git`, `ca-certificates`, `openssl-dev`, `zlib-dev`, `libffi-dev`, `fontconfig`, fonts, `file`, `pax-utils`.

The stealth build includes BoringSSL and bindgen, so CMake, Clang and libclang are required. Rendering builds use the upstream render feature.

## Build and verify

```sh
cd engine
./scripts/minis-setup.sh
CARGO_BUILD_JOBS=1 ./scripts/build-engine.sh
./scripts/verify-binary.sh vendor/obscura/target/release/obscura
./scripts/verify-binary.sh vendor/obscura/target/release/obscura-worker --no-help
```

The binary verification checks host architecture and, on Alpine, the ELF interpreter with `scanelf`. CI is the release gate for both musl architectures.

## Resource controls

- Keep at least 5 GB free disk for a first build; more is recommended.
- Use `CARGO_BUILD_JOBS=1` for low-memory containers, `2` as the default.
- Keep `$HOME/.cargo/registry`, `$HOME/.cargo/git` and upstream `target/` between runs.
- `CARGO_INCREMENTAL=0` reduces disk/memory pressure for release builds.
