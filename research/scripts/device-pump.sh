#!/data/data/com.termux/files/usr/bin/bash
# arg 0: a=T without i= (mpv today). arg 1: a=T with i=1 (proposed fix).
set -u
id="${1:-0}"
export PATH="$PREFIX/bin:$PATH"
cp /sdcard/Download/kitty_pump "$TMPDIR/kitty_pump"
chmod 755 "$TMPDIR/kitty_pump"
echo "pump id=$id start"
"$TMPDIR/kitty_pump" 360 640 120 "$id" 0 2>"/sdcard/Download/pump-$id.log"
echo "pump id=$id rc=$?"
tail -2 "/sdcard/Download/pump-$id.log"
