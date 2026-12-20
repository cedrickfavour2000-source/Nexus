#!/bin/sh
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
LOCK="$ROOT/upstream.lock"
DEST="$ROOT/vendor/obscura"
REF="$(sed -n 's/^ref=//p' "$LOCK")"
REPO="$(sed -n 's/^repository=//p' "$LOCK")"
[ -n "$REF" ] && [ -n "$REPO" ] || { echo "Invalid upstream.lock" >&2; exit 1; }

mkdir -p "$ROOT/vendor"
if [ -d "$DEST/.git" ]; then
  # Drop NEXUS build-time edits ([patch.crates-io] + lockfile) before moving.
  git -C "$DEST" checkout -- Cargo.toml Cargo.lock 2>/dev/null || true
  git -C "$DEST" fetch --depth 1 origin "$REF"
else
  [ ! -e "$DEST" ] || { echo "$DEST exists but is not a git checkout; move it aside first." >&2; exit 1; }
  git clone "$REPO" "$DEST"
fi
git -C "$DEST" checkout --detach "$REF"
ACTUAL="$(git -C "$DEST" rev-parse HEAD)"
[ "$ACTUAL" = "$REF" ] || { echo "Pin mismatch: expected $REF, got $ACTUAL" >&2; exit 1; }
git -C "$DEST" submodule update --init --recursive
printf 'Full upstream checkout ready: %s\n' "$ACTUAL"
