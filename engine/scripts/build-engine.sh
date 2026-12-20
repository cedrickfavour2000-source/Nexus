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
  # rustup's musl toolchain defaults to crt-static, which breaks build scripts
  # that dlopen libclang (bindgen) and proc-macros. Build dynamically against
  # musl: runtime needs `apk add libgcc libstdc++` on Alpine.
  if [ "${NEXUS_STATIC:-0}" = "1" ]; then
    # Fully static target binary while host build scripts/proc-macros stay
    # dynamic (bindgen must dlopen libclang). Host == target triple here, so
    # use cargo's host-config split (unstable; enabled on stable via
    # RUSTC_BOOTSTRAP for cargo config only).
    export RUSTC_BOOTSTRAP=1
    EXTRA_LINK=""
    # aarch64: V8's cpu-arm64.cc needs __clear_cache from static libgcc.
    case "$HOST" in aarch64-*) EXTRA_LINK=', "-C", "link-arg=-lgcc"' ;; esac
    mkdir -p "$ENGINE/.cargo"
    cat > "$ENGINE/.cargo/config.toml" <<EOF
target-applies-to-host = false

[unstable]
target-applies-to-host = true
host-config = true

[host]
rustflags = ["-C", "target-feature=-crt-static"]

[target.$HOST]
rustflags = ["-C", "target-feature=+crt-static", "-C", "link-arg=-Wl,--allow-multiple-definition"$EXTRA_LINK]
EOF
    TARGET_ARGS="--target $HOST"
  else
    export RUSTFLAGS="${RUSTFLAGS:--C target-feature=-crt-static}"
  fi
fi
TARGET_ARGS="${TARGET_ARGS:-}"
# NEXUS source patches for portability on emulated/minimal ARMv8 cores.
# crc32fast: don't trust the crc HWCAP alone (SIGILL in PNG screenshots on
# Minis). Applied as a [patch.crates-io] so the upstream checkout stays pinned.
if [ "${NEXUS_SKIP_PATCHES:-0}" != "1" ]; then
  if ! grep -q '^# NEXUS-PATCHES' "$ENGINE/Cargo.toml"; then
    if grep -q '^\[patch.crates-io\]' "$ENGINE/Cargo.toml"; then
      echo "Upstream already has [patch.crates-io]; merge NEXUS patches by hand." >&2; exit 6
    fi
    printf '\n# NEXUS-PATCHES\n[patch.crates-io]\ncrc32fast = { path = "%s" }\n' "$ROOT/patches/crc32fast" >> "$ENGINE/Cargo.toml"
  fi
  (cd "$ENGINE" && cargo update -p crc32fast)
fi
export CARGO_INCREMENTAL="${CARGO_INCREMENTAL:-0}"
export CARGO_BUILD_JOBS="${CARGO_BUILD_JOBS:-2}"
if [ -z "${LIBCLANG_PATH:-}" ]; then
  LIBCLANG_SO="$(ls /usr/lib/llvm*/lib/libclang.so* /usr/lib/libclang.so* 2>/dev/null | head -1 || true)"
  [ -n "$LIBCLANG_SO" ] && { LIBCLANG_PATH="$(dirname "$LIBCLANG_SO")"; export LIBCLANG_PATH; }
fi
echo "LIBCLANG_PATH=${LIBCLANG_PATH:-unset}"
cd "$ENGINE"
TDIR="${CARGO_TARGET_DIR:-$ENGINE/target}"
if [ -n "$TARGET_ARGS" ]; then OUT="$TDIR/$HOST/release"; else OUT="$TDIR/release"; fi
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
