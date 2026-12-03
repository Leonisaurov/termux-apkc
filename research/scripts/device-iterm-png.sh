#!/data/data/com.termux/files/usr/bin/bash
set -u
export PATH="$PREFIX/bin:$PATH"
printf "\033]1337;File=inline=1;width=40;height=20:"
base64 -w0 /sdcard/Download/test.png
printf "\a"
echo "iterm png sent"
