#!/bin/sh
# Build the pinned Obscura engine (obscura + obscura-worker).
# Features "render" and "stealth" are verified to exist in
# crates/obscura-cli/Cargo.toml at the pinned ref (see upstream.lock).
# V8 comes from rusty_v8 v150.4.0 prebuilt static libs, which are published for
# x86_64/aarch64-unknown-linux-musl (release profile only), so --release is required.
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
ENGINE="$ROOT/vendor/obscura"
FEATURES="${NEXUS_ENGINE_FEATURES:-render,stealth}"
[ -d "$ENGINE/.git" ] || "$ROOT/scripts/bootstrap-engine.sh"
if [ ! -f /etc/alpine-release ] && [ "${NEXUS_ALLOW_NON_ALPINE:-0}" != "1" ]; then
  echo "Not Alpine. Set NEXUS_ALLOW_NON_ALPINE=1 only for an intentional portability build." >&2
  exit 2
fi
export PATH="$HOME/.cargo/bin:$PATH"
HOST="$(rustc -vV | sed -n 's/^host: //p')"
if [ -f /etc/alpine-release ]; then
  case "$HOST" in *unknown-linux-musl) ;; *) echo "Alpine build requires a musl Rust host target (got $HOST)." >&2; exit 3 ;; esac
  # rustup's musl target links statically by default; make it explicit so the
  # binary runs on any Alpine (or empty) root without musl version coupling.
  # Apply crt-static only to the target (not host proc-macros) via --target.
  if [ "${NEXUS_DYNAMIC:-0}" != "1" ]; then
    TVAR="CARGO_TARGET_$(echo "$HOST" | tr 'a-z-' 'A-Z_')_RUSTFLAGS"
    export "$TVAR=-C target-feature=+crt-static"
  fi
  TARGET_ARGS="--target $HOST"
fi
TARGET_ARGS="${TARGET_ARGS:-}"
export CARGO_INCREMENTAL="${CARGO_INCREMENTAL:-0}"
export CARGO_BUILD_JOBS="${CARGO_BUILD_JOBS:-2}"
if [ -z "${LIBCLANG_PATH:-}" ]; then
  LIBCLANG_SO="$(ls /usr/lib/llvm*/lib/libclang.so* /usr/lib/libclang.so* 2>/dev/null | head -1 || true)"
  [ -n "$LIBCLANG_SO" ] && { LIBCLANG_PATH="$(dirname "$LIBCLANG_SO")"; export LIBCLANG_PATH; }
fi
echo "LIBCLANG_PATH=${LIBCLANG_PATH:-unset}"
cd "$ENGINE"
if [ -n "$TARGET_ARGS" ]; then OUT="$ENGINE/target/$HOST/release"; else OUT="$ENGINE/target/release"; fi
echo "Building obscura ($FEATURES) for $HOST at $(git rev-parse --short HEAD)"
cargo build --release --locked $TARGET_ARGS -p obscura-cli --bin obscura --bin obscura-worker --features "$FEATURES"
for b in obscura obscura-worker; do
  [ -x "$OUT/$b" ] || { echo "Build reported success but $b is missing" >&2; exit 5; }
done
"$OUT/obscura" --version
"$ROOT/scripts/verify-binary.sh" "$OUT/obscura"
"$ROOT/scripts/verify-binary.sh" "$OUT/obscura-worker" --no-help
echo "NEXUS engine build and local verification completed."
mkdir -p "$ROOT/dist" && cp "$OUT/obscura" "$OUT/obscura-worker" "$ROOT/dist/"
echo "Binaries copied to $ROOT/dist"
