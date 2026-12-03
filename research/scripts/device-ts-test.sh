#!/data/data/com.termux/files/usr/bin/bash
set -u
export PATH="$PREFIX/bin:$PATH"
cp /sdcard/Download/kitty_pump "$TMPDIR/kitty_pump"
chmod 755 "$TMPDIR/kitty_pump"
export KITTY_SHM_PATH="$TMPDIR/kitty-frame.bin"
echo "t=s path=$KITTY_SHM_PATH"
"$TMPDIR/kitty_pump" 1280 720 30 0 10 4096
echo "ts rc=$?"
