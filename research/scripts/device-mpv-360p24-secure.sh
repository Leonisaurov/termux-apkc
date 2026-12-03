#!/data/data/com.termux/files/usr/bin/bash
# Real-time 360p24 regression on the hardened build. stdout must stay on the PTY:
# vo=kitty writes the image APCs there; only stderr goes to the log.
set -u
export PATH="$PREFIX/bin:$PATH"
LOG=/sdcard/Download/mpv-360p24-secure.log
: > "$LOG"
start=$(date +%s)
mpv --no-config --msg-level=all=warn --hwdec=no --profile=sw-fast \
    --vo=kitty --vo-kitty-use-shm=no --vo-kitty-alt-screen=no \
    --vo-kitty-width=360 --vo-kitty-height=640 \
    /sdcard/Download/f360p24.mp4 2>>"$LOG"
rc=$?
end=$(date +%s)
echo "rc=$rc elapsed=$((end - start))s" >> "$LOG"
