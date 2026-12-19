#!/bin/sh
# Install/activate stable Rust without depending on the Alpine rust package age.
set -eu
if ! command -v rustup >/dev/null 2>&1; then
  if [ ! -x "$HOME/.cargo/bin/rustup" ]; then
    command -v curl >/dev/null 2>&1 || { echo "curl is required to install rustup" >&2; exit 1; }
    tmp="$(mktemp)"
    trap 'rm -f "$tmp"' EXIT HUP INT TERM
    curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs -o "$tmp"
    sh "$tmp" -y --profile minimal --default-toolchain stable
  fi
fi
export PATH="$HOME/.cargo/bin:$PATH"
command -v rustup >/dev/null 2>&1 || { echo "rustup installation failed" >&2; exit 1; }
rustup toolchain install stable --profile minimal
rustup default stable
rustup update stable
rustc --version
cargo --version
