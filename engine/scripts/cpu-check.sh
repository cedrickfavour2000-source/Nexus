#!/bin/sh
# NEXUS CPU check: compares what the kernel tells programs (AT_HWCAP) with
# what /proc/cpuinfo lists. A mismatch means feature-detecting code may run
# instructions the (emulated) CPU can't execute -> "Illegal instruction".
# Usage: sh cpu-check.sh   (busybox-compatible, no root needed)
set -u
echo "arch: $(uname -m)"
FEAT="$(grep -m1 '^Features' /proc/cpuinfo 2>/dev/null | cut -d: -f2-)"
echo "cpuinfo Features:${FEAT:- (none)}"
[ "$(uname -m)" = aarch64 ] || { echo "Not aarch64; nothing to compare."; exit 0; }
# /proc/self/auxv: pairs of little-endian u64 (type, value). AT_HWCAP = 16.
HW="$(od -An -v -tu8 -w16 /proc/self/auxv 2>/dev/null | awk '$1==16{print $2; exit}')"
if [ -z "$HW" ]; then echo "AT_HWCAP: unreadable"; exit 0; fi
echo "AT_HWCAP: $HW"
bad=0
check() { # name bit
  set_hw=$(( (HW >> $2) & 1 ))
  case " $FEAT " in *" $1 "*) in_ci=1 ;; *) in_ci=0 ;; esac
  printf '  %-8s hwcap=%s cpuinfo=%s\n' "$1" "$set_hw" "$in_ci"
  [ "$set_hw" = 1 ] && [ "$in_ci" = 0 ] && bad=1
}
check fp 0; check asimd 1; check aes 3; check pmull 4; check sha1 5
check sha2 6; check crc32 7; check atomics 8; check fphp 9; check asimdhp 10
check asimdrdm 12; check jscvt 13; check fcma 14; check lrcpc 15; check dcpop 16
check sha3 17; check asimddp 20; check sha512 21; check sve 22
if [ "$bad" = 1 ]; then
  echo "MISMATCH: HWCAP claims features cpuinfo does not list. Run obscura with NEXUS_NO_HW_CRC=1 if you use an old build."
else
  echo "OK: HWCAP and cpuinfo agree."
fi
