#!/system/bin/sh
# Run the shared-memory transport matrix on the device (shell uid, separate processes).
BIN=/data/local/tmp/shm_bench
OUT=/data/local/tmp/shm-results.jsonl
: > "$OUT"
for size in 691200 2764800 6220800; do
    for mode in base64 file memfd memfdring; do
        for run in 1 2 3; do
            echo "{\"size\":$size,\"mode\":\"$mode\",\"run\":$run}" >> "$OUT"
            "$BIN" "$mode" "$size" 40 >> "$OUT" 2>>"$OUT"
        done
    done
done
# Backpressure: slow consumer, ring buffer of 3.
for size in 691200 2764800; do
    echo "{\"size\":$size,\"mode\":\"memfdring-slow\",\"run\":1}" >> "$OUT"
    "$BIN" memfdring "$size" 20 5000 >> "$OUT" 2>>"$OUT"
done
cat "$OUT"
