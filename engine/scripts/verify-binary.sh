#!/bin/sh
# Verify an engine binary: architecture, libc linkage, and that it starts.
# On Alpine a glibc-linked binary (ld-linux*) is a hard failure.
set -eu
BIN="${1:?usage: verify-binary.sh /path/to/binary [--no-help]}"
NOHELP="${2:-}"
[ -x "$BIN" ] || { echo "Not executable: $BIN" >&2; exit 1; }
command -v file >/dev/null 2>&1 || { echo "file(1) missing; install it (apk add file)." >&2; exit 3; }
INFO="$(file -L "$BIN")"; echo "$INFO"
case "$(uname -m)" in
  x86_64) echo "$INFO" | grep -Eq 'x86-64|x86_64' || { echo "Architecture mismatch." >&2; exit 2; } ;;
  aarch64) echo "$INFO" | grep -Eq 'aarch64|ARM aarch64' || { echo "Architecture mismatch." >&2; exit 2; } ;;
esac
if echo "$INFO" | grep -q 'ld-linux'; then
  if [ -f /etc/alpine-release ]; then echo "glibc-linked binary on Alpine: will not run. Rebuild for musl." >&2; exit 4; fi
  echo "Linkage: dynamic glibc"
elif echo "$INFO" | grep -q 'ld-musl'; then
  echo "Linkage: dynamic musl (needs libgcc/libstdc++ from apk at runtime)"
elif echo "$INFO" | grep -Eq 'statically linked|static-pie'; then
  echo "Linkage: static (runs on any Linux root of this arch)"
fi
if [ "${NEXUS_STATIC:-0}" = "1" ] && ! echo "$INFO" | grep -Eq "statically linked|static-pie"; then
  echo "NEXUS_STATIC=1 but binary is not static." >&2; ldd "$BIN" || true; exit 6
fi
ldd "$BIN" 2>&1 || true
if [ "$NOHELP" != "--no-help" ]; then "$BIN" --help >/dev/null; fi
echo "Binary checks passed: $BIN"
