#!/data/data/com.termux/files/usr/bin/bash
export PATH="$PREFIX/bin:$PATH"
chafa --format iterm --size 10x5 /sdcard/Download/test.png > /sdcard/Download/iterm.bin
echo "rc=$?"
