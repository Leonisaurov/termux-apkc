#!/data/data/com.termux/files/usr/bin/bash
# MPV/Kitty baseline on the physical device. Run from a Termux terminal.
set -u
export PATH="$PREFIX/bin:$PATH"
out=/sdcard/Download
log=$out/mpv-bench.txt
: > "$log"

run() {
    name=$1; shift
    start=$(date +%s%N)
    timeout 120 mpv --no-config --input-terminal=no --msg-level=all=warn \
        --term-status-msg='status t=${time-pos} drop=${drop-frame-count} vodrop=${vo-drop-frame-count} mistimed=${mistimed-frame-count}' \
        --hwdec=no --profile=sw-fast "$@" 2>"$out/mpv-$name.err"
    rc=$?
    end=$(date +%s%N)
    ms=$(( (end - start) / 1000000 ))
    printf '%s rc=%d ms=%d\n' "$name" "$rc" "$ms" >> "$log"
    tail -4 "$out/mpv-$name.err" | sed 's/^/  /' >> "$log"
    echo "done $name rc=$rc ${ms}ms"
}

# A. shared memory must fail: this build has no POSIX shm.
run shm-yes --vo=kitty --vo-kitty-use-shm=yes --frames=1 \
    --vo-kitty-width=360 --vo-kitty-height=640 \
    "$out/f360p24.mp4"

# B. decoder ceiling, no terminal output.
run null-360p24 --vo=null --untimed --frames=360 "$out/f360p24.mp4"

# C. Kitty over Base64, as fast as the pipeline allows.
run kitty-360p24-untimed --vo=kitty --vo-kitty-use-shm=no \
    --vo-kitty-alt-screen=no --vo-kitty-width=360 --vo-kitty-height=640 \
    --untimed --frames=360 "$out/f360p24.mp4"

# D. Kitty real-time 15 s playback.
run kitty-360p24-realtime --vo=kitty --vo-kitty-use-shm=no \
    --vo-kitty-alt-screen=no --vo-kitty-width=360 --vo-kitty-height=640 \
    "$out/f360p24.mp4"

# E. 720p30 throughput.
run kitty-720p30-untimed --vo=kitty --vo-kitty-use-shm=no \
    --vo-kitty-alt-screen=no --vo-kitty-width=720 --vo-kitty-height=1280 \
    --untimed --frames=450 "$out/f720p30.mp4"

# F. 720p30 real-time.
run kitty-720p30-realtime --vo=kitty --vo-kitty-use-shm=no \
    --vo-kitty-alt-screen=no --vo-kitty-width=720 --vo-kitty-height=1280 \
    "$out/f720p30.mp4"

echo "== summary =="
cat "$log"
