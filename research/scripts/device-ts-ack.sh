#!/data/data/com.termux/files/usr/bin/bash
set -u
export PATH="$PREFIX/bin:$PATH"
cp /sdcard/Download/kitty_pump "$TMPDIR/kitty_pump"
chmod 755 "$TMPDIR/kitty_pump"
export KITTY_SHM_PATH="$TMPDIR/kitty-frame.bin"
export KITTY_SHM_RING=${5:-8}
w=$1; h=$2; n=$3; fps=$4
timeout -k 5 20 "$TMPDIR/kitty_pump" "$w" "$h" "$n" 0 "$fps" 4096 2>"/sdcard/Download/ts-ack-${w}x${h}.log"
echo "ts ack ${w}x${h} rc=$?"
