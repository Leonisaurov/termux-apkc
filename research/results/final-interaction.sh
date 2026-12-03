#!/usr/bin/env bash
# Interaction gate on the final APK: keyboard, selection, split panes + divider
# drag and rotation while a 720p60 t=s video plays. Screenshots are the oracle.
set -uo pipefail
out=/home/leonisauro/Develop/Android/termux-apkc-integration/research/results/final-interaction
mkdir -p "$out"
adb push /home/leonisauro/Develop/Android/termux-apkc-integration/research/scripts/device-video-run.sh /sdcard/Download/device-video-run.sh >/dev/null
snap() { adb exec-out screencap -p > "$out/$1.png"; }

adb shell input keyevent KEYCODE_WAKEUP
adb shell am force-stop com.termux >/dev/null 2>&1
adb shell am start -n com.termux/.app.TermuxActivity >/dev/null
sleep 3
adb logcat -c >/dev/null 2>&1
adb shell input text "bash"
adb shell input keyevent KEYCODE_ENTER
sleep 1
# 1200 frames @ 60 fps = ~20 s so gestures happen mid-playback.
adb shell input text "bash%s/sdcard/Download/device-video-run.sh%s1280%s720%s1200%s60"
adb shell input keyevent KEYCODE_ENTER
sleep 2
snap keyboard-video

# Text selection on a line above the video rectangle.
adb shell input swipe 120 110 120 110 900
sleep 1
snap selection-video
adb shell input keyevent KEYCODE_BACK
sleep 1

# CTRL+ALT+SHIFT+V -> split pane (patched shortcut).
adb shell input keycombination 113 57 59 50
sleep 2
snap split-video
# Drag the divider halfway and capture before releasing.
adb shell input motionevent DOWN 540 620
adb shell input motionevent MOVE 420 620
sleep 1
snap split-drag-mid
adb shell input motionevent UP 420 620
sleep 1
snap split-after-drag

# Rotation while the video is still playing.
adb shell settings put system accelerometer_rotation 0
adb shell settings put system user_rotation 1
sleep 3
snap rotation-landscape
adb shell pidof com.termux > "$out/pid-after-rotation.txt"
adb shell settings put system user_rotation 0
sleep 2
snap rotation-restored

adb shell cat /sdcard/Download/video-1280x720.log > "$out/producer.log"
adb logcat -d > "$out/logcat.txt"
echo "termux pid after rotation: $(cat "$out/pid-after-rotation.txt")"
echo "producer tail:"; tail -3 "$out/producer.log"
echo "fatal/sigbus: $(grep -cE 'SIGBUS|FATAL EXCEPTION|ANR in com.termux' "$out/logcat.txt")"
echo "captures:"; ls "$out"/*.png
