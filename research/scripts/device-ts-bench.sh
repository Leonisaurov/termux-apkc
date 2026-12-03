#!/data/data/com.termux/files/usr/bin/bash
set -u
export PATH="$PREFIX/bin:$PATH"
export KITTY_SHM_PATH="$TMPDIR/kitty-frame.bin"
w=$1; h=$2; n=$3
"$TMPDIR/kitty_pump" "$w" "$h" "$n" 0 0 4096 2>"/sdcard/Download/ts-${w}x${h}.log"
echo "ts ${w}x${h} rc=$?"
