#!/data/data/com.termux/files/usr/bin/bash
# Final 360p24 MPV run on the optimized build.
set -u
export PATH="$PREFIX/bin:$PATH"
out=/sdcard/Download
start=$(date +%s%N)
mpv --no-config --msg-level=all=warn \
    --term-status-msg='status t=${time-pos} drop=${drop-frame-count} vodrop=${vo-drop-frame-count}' \
    --hwdec=no --profile=sw-fast --vo=kitty --vo-kitty-use-shm=no \
    --vo-kitty-alt-screen=no --vo-kitty-width=360 --vo-kitty-height=640 \
    --untimed --frames=360 "$out/f360p24.mp4" 2>"$out/mpv-final.err"
rc=$?
end=$(date +%s%N)
ms=$(( (end - start) / 1000000 ))
echo "mpv-final rc=$rc ms=$ms fps=$(awk -v m="$ms" 'BEGIN{printf "%.2f", 360000/m}')" | tee -a "$out/mpv-final.txt"
echo DONE
