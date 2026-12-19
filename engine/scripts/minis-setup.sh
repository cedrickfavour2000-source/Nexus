#!/bin/sh
set -eu
[ -f /etc/alpine-release ] || { echo "This helper is for the Minis Alpine container." >&2; exit 2; }
ARCH="$(uname -m)"
case "$ARCH" in x86_64|aarch64) ;; *) echo "Unsupported Alpine musl architecture: $ARCH" >&2; exit 3 ;; esac

apk update
apk add --no-cache \
  bash build-base cmake clang llvm llvm-dev clang-dev clang-libs libstdc++-dev g++ \
  python3 pkgconf musl-dev linux-headers curl git perl \
  ca-certificates openssl-dev zlib-dev libffi-dev file pax-utils \
  fontconfig ttf-dejavu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
"$ROOT/scripts/rust-toolchain.sh"
export PATH="$HOME/.cargo/bin:$PATH"
echo "Alpine: $(cat /etc/alpine-release)"
echo "Architecture: $ARCH"
echo "Rust target: $(rustc -vV | sed -n 's/^host: //p')"
case "$(rustc -vV | sed -n 's/^host: //p')" in
  *unknown-linux-musl) ;;
  *) echo "Rust host target is not musl; refusing an accidental glibc build." >&2; exit 4 ;;
esac
LIBCLANG_SO="$(ls /usr/lib/llvm*/lib/libclang.so* /usr/lib/libclang.so* 2>/dev/null | head -1 || true)"
[ -n "$LIBCLANG_SO" ] && export LIBCLANG_PATH="$(dirname "$LIBCLANG_SO")"
printf 'LIBCLANG_PATH=%s\n' "${LIBCLANG_PATH:-auto}"
echo "Build dependencies and stable musl Rust toolchain are ready."
