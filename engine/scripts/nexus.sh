#!/bin/sh
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
ENGINE="${NEXUS_ENGINE_BIN:-$ROOT/vendor/obscura/target/release/obscura}"
CONFIG="${XDG_CONFIG_HOME:-$HOME/.config}/nexus"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}/nexus"
PROFILE="${NEXUS_PROFILE:-default}"
usage() {
cat <<'EOF'
NEXUS command facade
  nexus doctor
  nexus fetch URL [Obscura fetch options]
  nexus serve [Obscura serve options]
  nexus mcp [Obscura MCP options]
  nexus identity [Obscura identity subcommand]
Environment:
  NEXUS_PROFILE=default       isolated profile name
  NEXUS_PRIVACY_TRANSPORT=1   use upstream --stealth by default
  NEXUS_IDENTITY=name         select a saved upstream identity
  OBSCURA_CDP_TOKEN           required by upstream for non-loopback CDP
EOF
}
[ -x "$ENGINE" ] || { echo "Engine not built: $ENGINE" >&2; exit 127; }
case "$PROFILE" in *[!A-Za-z0-9._-]*|'') echo "Invalid NEXUS_PROFILE; use letters, digits, dot, underscore or hyphen." >&2; exit 2 ;; esac
mkdir -p "$CONFIG" "$DATA/profiles/$PROFILE"
chmod 700 "$CONFIG" "$DATA" "$DATA/profiles" "$DATA/profiles/$PROFILE"
PROFILE_DIR="$DATA/profiles/$PROFILE"
cmd="${1:-help}"; [ "$#" -eq 0 ] || shift
case "$cmd" in
 doctor)
   echo "NEXUS Browser 0.6.0"
   echo "OS: $(uname -s) / $(uname -m)"
   [ ! -f /etc/alpine-release ] || echo "Alpine: $(cat /etc/alpine-release)"
   echo "Engine: $("$ENGINE" --version 2>&1 | head -n 1)"
   echo "Profile: $PROFILE_DIR"
   echo "Profile permissions: $(ls -ld "$PROFILE_DIR" | awk '{print $1}')"
   echo "CDP default: loopback; remote binds require upstream token enforcement"
   ;;
 fetch|serve|mcp)
   # Enforce secure CDP policy before invoking upstream. Upstream also enforces
   # OBSCURA_CDP_TOKEN for non-loopback serve binds.
   if [ "$cmd" = "serve" ]; then
     HOST="127.0.0.1"
     prev=""
     for arg in "$@"; do
       if [ "$prev" = "--host" ]; then HOST="$arg"; prev=""; continue; fi
       case "$arg" in --host=*) HOST="${arg#--host=}" ;; --host) prev="--host" ;; esac
     done
     case "$HOST" in 127.0.0.1|::1|localhost) ;; *)
       TOKEN="${OBSCURA_CDP_TOKEN:-}"
       [ "${#TOKEN}" -ge 32 ] || { echo "Refusing remote CDP bind: set OBSCURA_CDP_TOKEN to at least 32 characters." >&2; exit 10; }
       ;;
     esac
     set -- "$@" --storage-dir "$PROFILE_DIR"
   fi
   set -- "$cmd" "$@"
   if [ "${NEXUS_PRIVACY_TRANSPORT:-1}" = "1" ]; then set -- --stealth "$@"; fi
   if [ -n "${NEXUS_IDENTITY:-}" ]; then set -- --identity "$NEXUS_IDENTITY" "$@"; fi
   exec "$ENGINE" "$@"
   ;;
 identity) exec "$ENGINE" identity "$@" ;;
 help|-h|--help) usage ;;
 *) echo "Unknown NEXUS command: $cmd" >&2; usage >&2; exit 2 ;;
esac
