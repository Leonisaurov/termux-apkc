#!/usr/bin/env bash
# MPV 360p24 regression for the 4095-byte stream-batch fix (Base64/streaming path).
set -uo pipefail
out=/home/leonisauro/Develop/Android/termux-apkc-integration/research/results/fix4095-360p24
mkdir -p "$out"
adb push /home/leonisauro/Develop/Android/termux-apkc-integration/research/scripts/device-mpv-realtime.sh /sdcard/Download/device-mpv-realtime.sh >/dev/null
adb shell input keyevent KEYCODE_WAKEUP
adb shell am force-stop com.termux >/dev/null 2>&1
adb shell am start -n com.termux/.app.TermuxActivity >/dev/null
sleep 3
adb logcat -c >/dev/null 2>&1
adb shell input text "bash"
adb shell input keyevent KEYCODE_ENTER
sleep 1
adb shell input text "bash%s/sdcard/Download/device-mpv-realtime.sh"
adb shell input keyevent KEYCODE_ENTER
sleep 9
adb exec-out screencap -p > "$out/screenshot-mid.png"
sleep 9
adb exec-out screencap -p > "$out/screenshot-end.png"
adb shell cat /sdcard/Download/mpv-realtime.txt > "$out/mpv-realtime.txt"
adb shell cat /sdcard/Download/mpv-realtime.err > "$out/mpv-realtime.err"
adb logcat -d > "$out/logcat.txt"
echo "MPV result:"; cat "$out/mpv-realtime.txt"
echo "AIOOBE/FATAL: $(grep -cE 'ArrayIndexOutOfBounds|FATAL EXCEPTION|SIGBUS' "$out/logcat.txt")"
echo "Capture: $out/screenshot-mid.png"
