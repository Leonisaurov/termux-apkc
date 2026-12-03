#!/data/data/com.termux/files/usr/bin/bash
# Long t=s ring producer for interaction captures.
set -u
export PATH="$PREFIX/bin:$PATH"
cp /sdcard/Download/kitty_pump "$TMPDIR/kitty_pump"
chmod 755 "$TMPDIR/kitty_pump"
export KITTY_SHM_PATH="$TMPDIR/kitty-final.bin"
export KITTY_SHM_RING=8
w=$1; h=$2; n=$3; fps=$4
"$TMPDIR/kitty_pump" "$w" "$h" "$n" 0 "$fps" 4096 2>"/sdcard/Download/video-${w}x${h}.log"
echo "VIDEO_DONE rc=$? ${w}x${h} ${n}frames ${fps}fps"
