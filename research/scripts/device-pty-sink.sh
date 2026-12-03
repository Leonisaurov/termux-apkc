#!/data/data/com.termux/files/usr/bin/bash
# Measure how fast the app consumes plain text from the pty.
set -u
bytes="${1:-20000000}"
log=/sdcard/Download/pty-sink.log
start=$(date +%s%N)
head -c "$bytes" /dev/zero | tr '\0' 'A'
end=$(date +%s%N)
ms=$(( (end - start) / 1000000 ))
echo "" >> "$log"
echo "bytes=$bytes ms=$ms mbps=$(awk -v b="$bytes" -v m="$ms" 'BEGIN{printf "%.2f", (b/1048576)/(m/1000)}')" >> "$log"
echo "pty bytes=$bytes ms=$ms"
