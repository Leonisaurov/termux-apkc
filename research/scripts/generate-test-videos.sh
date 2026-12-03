#!/usr/bin/env bash
# Deterministic H.264 clips for terminal-graphics experiments.
#
# Every frame carries its own frame number, timestamp and a moving colour bar,
# so a consumer can prove which frame it displayed and detect reordering,
# duplication or tearing. The pattern uses only stock FFmpeg filters.
#
# Usage:
#   bash scripts/generate-test-videos.sh OUTPUT_DIR [DURATION_SECONDS]
set -euo pipefail

out="${1:?output dir required}"
duration="${2:-15}"
mkdir -p "$out"

command -v ffmpeg >/dev/null || { echo "ffmpeg required" >&2; exit 127; }
filters=$(ffmpeg -hide_banner -filters 2>/dev/null || true)
case "$filters" in
    *drawtext*) ;;
    *) echo "ffmpeg needs the drawtext filter (libfreetype)" >&2; exit 1 ;;
esac

font=""
for candidate in \
    /usr/share/fonts/TTF/DejaVuSansMono-Bold.ttf \
    /usr/share/fonts/dejavu/DejaVuSansMono-Bold.ttf \
    /usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf \
    /usr/share/fonts/noto/NotoSansMono-Bold.ttf; do
    if [ -f "$candidate" ]; then font="$candidate"; break; fi
done

manifest="$out/manifest.tsv"
printf 'file\twidth\theight\tfps\tduration\tframes\tcodec\tsha256\n' > "$manifest"

profiles=(
    "360 640 24"
    "360 640 60"
    "720 1280 30"
    "720 1280 60"
    "1920 1080 30"
    "1920 1080 60"
)

for profile in "${profiles[@]}"; do
    read -r w h fps <<<"$profile"
    name="frameid-${w}x${h}-${fps}fps.mp4"
    path="$out/$name"
    frames=$((duration * fps))

    # testsrc2 gives gradients + motion; the burned overlay gives a frame id.
    # A horizontal position marker makes dropped/duplicated frames obvious.
    draw="drawtext=text='F %{frame_num} / %{pts\\:hms}':x=8:y=8:fontsize=$((w / 18)):fontcolor=white:box=1:boxcolor=black@0.7"
    if [ -n "$font" ]; then
        draw="$draw:fontfile=$font"
    fi
    draw="$draw,drawbox=x='mod(t*120\\,${w}-40)':y='h-60':w=40:h=40:color=magenta@1:t=fill"

    ffmpeg -hide_banner -loglevel error -y \
        -f lavfi -i "testsrc2=size=${w}x${h}:rate=${fps}" \
        -vf "$draw" -t "$duration" -an \
        -c:v libx264 -preset veryfast -crf 18 -pix_fmt yuv420p \
        -g "$fps" -movflags +faststart "$path"

    actual_frames=$(ffprobe -v error -count_frames -select_streams v:0 \
        -show_entries stream=nb_read_frames -of default=nw=1:nk=1 "$path")
    sha=$(sha256sum "$path" | cut -d' ' -f1)
    printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' \
        "$name" "$w" "$h" "$fps" "$duration" "$actual_frames" "h264" "$sha" >> "$manifest"
    echo "generated $name ($actual_frames frames)"
done

echo "manifest: $manifest"
