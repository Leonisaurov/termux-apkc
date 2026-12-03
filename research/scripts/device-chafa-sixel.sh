#!/data/data/com.termux/files/usr/bin/bash
set -u
export PATH="$PREFIX/bin:$PATH"
chafa --format sixel --size 40x20 /sdcard/Download/test.png
echo "chafa sixel rc=$?"
