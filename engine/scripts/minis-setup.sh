#!/bin/sh
set -eu
[ -f /etc/alpine-release ] || { echo "This helper is for the Minis Alpine container." >&2; exit 2; }
ARCH="$(uname -m)"
case "$ARCH" in x86_64|aarch64) ;; *) echo "Unsupported Alpine musl architecture: $ARCH" >&2; exit 3 ;; esac

apk update
apk add --no-cache \
  bash build-base cmake clang llvm llvm-dev libclang libclang-dev \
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
if command -v llvm-config >/dev/null 2>&1; then
  LIBCLANG_DIR="$(llvm-config --libdir)"
  [ -d "$LIBCLANG_DIR" ] && export LIBCLANG_PATH="$LIBCLANG_DIR"
fi
printf 'LIBCLANG_PATH=%s\n' "${LIBCLANG_PATH:-auto}"
echo "Build dependencies and stable musl Rust toolchain are ready."
