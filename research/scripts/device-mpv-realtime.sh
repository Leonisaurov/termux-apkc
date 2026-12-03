#!/data/data/com.termux/files/usr/bin/bash
# Real-time 15 s playback, 360x640@24, Kitty over the pty.
set -u
export PATH="$PREFIX/bin:$PATH"
out=/sdcard/Download
start=$(date +%s%N)
mpv --no-config --msg-level=all=warn --hwdec=no --profile=sw-fast \
    --vo=kitty --vo-kitty-use-shm=no --vo-kitty-alt-screen=no \
    --vo-kitty-width=360 --vo-kitty-height=640 \
    "$out/f360p24.mp4" 2>"$out/mpv-realtime.err"
rc=$?
end=$(date +%s%N)
ms=$(( (end - start) / 1000000 ))
echo "mpv-realtime rc=$rc ms=$ms" | tee -a "$out/mpv-realtime.txt"
echo DONE
