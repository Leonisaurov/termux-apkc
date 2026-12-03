#!/data/data/com.termux/files/usr/bin/bash
# MPV/Kitty real transport benchmark. MPV keeps its terminal input enabled so
# replies written by Termux cannot fill the PTY and deadlock the pipeline.
set -u
export PATH="$PREFIX/bin:$PATH"
out=/sdcard/Download
log=$out/mpv-bench2.txt
: > "$log"

run() {
    name=$1; shift
    start=$(date +%s%N)
    timeout -k 5 90 mpv --no-config --msg-level=all=warn \
        --term-status-msg='status t=${time-pos} drop=${drop-frame-count} vodrop=${vo-drop-frame-count} mistimed=${mistimed-frame-count}' \
        --hwdec=no --profile=sw-fast "$@" 2>"$out/mpv2-$name.err"
    rc=$?
    end=$(date +%s%N)
    ms=$(( (end - start) / 1000000 ))
    printf '%s rc=%d ms=%d\n' "$name" "$rc" "$ms" >> "$log"
    grep -o 'status .*' "$out/mpv2-$name.err" | tail -1 | sed 's/^/  /' >> "$log"
    echo "done $name rc=$rc ${ms}ms"
}

run kitty-360p24-untimed --vo=kitty --vo-kitty-use-shm=no \
    --vo-kitty-alt-screen=no --vo-kitty-width=360 --vo-kitty-height=640 \
    --untimed --frames=360 "$out/f360p24.mp4"

run kitty-360p24-realtime --vo=kitty --vo-kitty-use-shm=no \
    --vo-kitty-alt-screen=no --vo-kitty-width=360 --vo-kitty-height=640 \
    "$out/f360p24.mp4"

run kitty-720p30-untimed --vo=kitty --vo-kitty-use-shm=no \
    --vo-kitty-alt-screen=no --vo-kitty-width=720 --vo-kitty-height=1280 \
    --untimed --frames=450 "$out/f720p30.mp4"

run kitty-720p30-realtime --vo=kitty --vo-kitty-use-shm=no \
    --vo-kitty-alt-screen=no --vo-kitty-width=720 --vo-kitty-height=1280 \
    "$out/f720p30.mp4"

echo "== summary =="
cat "$log"
