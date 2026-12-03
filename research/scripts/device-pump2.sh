#!/data/data/com.termux/files/usr/bin/bash
# args: image_id frames chunk_bytes [width height]
set -u
id="${1:-0}"; frames="${2:-60}"; chunk="${3:-4096}"; w="${4:-360}"; h="${5:-640}"
export PATH="$PREFIX/bin:$PATH"
cp /sdcard/Download/kitty_pump "$TMPDIR/kitty_pump"
chmod 755 "$TMPDIR/kitty_pump"
log="/sdcard/Download/pump-${w}x${h}-${id}-${chunk}.log"
echo "pump id=$id frames=$frames chunk=$chunk size=${w}x${h}"
"$TMPDIR/kitty_pump" "$w" "$h" "$frames" "$id" 0 "$chunk" 2>"$log"
echo "rc=$?"
tail -1 "$log"
