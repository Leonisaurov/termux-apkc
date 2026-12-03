#!/usr/bin/env bash
# Adversarial t=s gate on the final APK: symlink, FIFO, truncated, .ack symlink,
# 2600x2200 huge geometry, outside-tmp, and a killed producer. Oracle: logcat
# rejections + a live Termux process with no SIGBUS/FATAL.
set -uo pipefail
out=/home/leonisauro/Develop/Android/termux-apkc-integration/research/results/final-adversarial
mkdir -p "$out"
for s in device-ts-adversarial.sh device-ts-huge.sh; do
  adb push /home/leonisauro/Develop/Android/termux-apkc-integration/research/scripts/$s /sdcard/Download/$s >/dev/null
done
adb shell input keyevent KEYCODE_WAKEUP
adb shell am force-stop com.termux >/dev/null 2>&1
adb shell setprop log.tag.TermuxTsSecure DEBUG
adb shell am start -n com.termux/.app.TermuxActivity >/dev/null
sleep 3
adb logcat -c >/dev/null 2>&1
adb shell input text "bash"
adb shell input keyevent KEYCODE_ENTER
sleep 1
adb shell input text "bash%s/sdcard/Download/device-ts-adversarial.sh"
adb shell input keyevent KEYCODE_ENTER
sleep 6
adb shell input text "bash%s/sdcard/Download/device-ts-huge.sh"
adb shell input keyevent KEYCODE_ENTER
sleep 2
adb exec-out screencap -p > "$out/screenshot.png"
adb shell cat /sdcard/Download/ts-adversarial.log > "$out/script.log"
adb logcat -d > "$out/logcat.txt"
adb shell pidof com.termux > "$out/pid.txt"
echo "pid=$(cat "$out/pid.txt")"
echo "--- script log ---"; cat "$out/script.log"
echo "--- secure rejections ---"; grep 'TermuxTsSecure' "$out/logcat.txt" | grep -vE 'accept seq|ack ok seq|coalesced ack seq|superseded ack seq' | head -25
echo "--- fatal/sigbus ---"; grep -cE 'SIGBUS|FATAL EXCEPTION|ANR in com.termux' "$out/logcat.txt"
echo "--- capture ---"; echo "$out/screenshot.png"
