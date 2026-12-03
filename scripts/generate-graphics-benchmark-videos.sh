#!/usr/bin/env bash
set -euo pipefail

# Deterministic moving test patterns for measuring terminal graphics playback.
# Requires FFmpeg built with the libx264 encoder. These are benchmark inputs,
# not a claim that a given Android device can sustain any listed profile.

output_dir="${1:-graphics-benchmark-videos}"
duration_seconds="${DURATION_SECONDS:-30}"
[[ "$duration_seconds" =~ ^[1-9][0-9]*$ ]] || {
    echo "DURATION_SECONDS must be a positive integer" >&2
    exit 2
}
command -v ffmpeg >/dev/null || { echo "ffmpeg is required" >&2; exit 127; }
command -v ffprobe >/dev/null || { echo "ffprobe is required" >&2; exit 127; }
ffmpeg -hide_banner -encoders 2>/dev/null | grep -q 'libx264' || {
    echo "ffmpeg must include the libx264 encoder" >&2
    exit 1
}
mkdir -p "$output_dir"
manifest="$output_dir/manifest.tsv"
printf 'file\twidth\theight\tfps\tduration_seconds\tcodec\tsha256\n' > "$manifest"

profiles=(
    "360 640 24"
    "480 854 30"
    "720 1280 30"
    "720 1280 60"
    "1080 1920 30"
    "1080 1920 60"
)

for profile in "${profiles[@]}"; do
    read -r width height fps <<< "$profile"
    name="testsrc2-${width}x${height}-${fps}fps.mp4"
    path="$output_dir/$name"
    ffmpeg -hide_banner -loglevel error -y \
        -f lavfi -i "testsrc2=size=${width}x${height}:rate=${fps}" \
        -t "$duration_seconds" -an -c:v libx264 -preset veryfast -crf 18 \
        -pix_fmt yuv420p -g "$fps" -movflags +faststart "$path"
    codec=$(ffprobe -v error -select_streams v:0 -show_entries stream=codec_name \
        -of default=noprint_wrappers=1:nokey=1 "$path")
    actual_width=$(ffprobe -v error -select_streams v:0 -show_entries stream=width \
        -of default=noprint_wrappers=1:nokey=1 "$path")
    actual_height=$(ffprobe -v error -select_streams v:0 -show_entries stream=height \
        -of default=noprint_wrappers=1:nokey=1 "$path")
    actual_fps=$(ffprobe -v error -select_streams v:0 -show_entries stream=avg_frame_rate \
        -of default=noprint_wrappers=1:nokey=1 "$path")
    sha256=$(sha256sum "$path" | cut -d ' ' -f 1)
    printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\n' \
        "$name" "$actual_width" "$actual_height" "$actual_fps" "$duration_seconds" "$codec" "$sha256" >> "$manifest"
done

echo "Generated six ${duration_seconds}-second H.264 patterns. Manifest: $manifest"
