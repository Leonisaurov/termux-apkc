#!/usr/bin/env bash
# Final-branch t=s measurement: producer frames, traversal trace, secure debug acks.
# Usage: final-measure.sh W H N FPS PREFIX [trace|notrace]
set -uo pipefail
w=$1; h=$2; n=$3; fps=$4; prefix=$5; mode=${6:-trace}
root=/home/leonisauro/Develop/Android/termux-apkc-integration
project=/home/leonisauro/Develop/Research/termux-graphics-research
out=$root/research/results/$prefix
mkdir -p "$out"
adb push "$project/scripts/device-ts-ack.sh" /sdcard/Download/device-ts-ack.sh >/dev/null
adb shell chmod 755 /sdcard/Download/device-ts-ack.sh
adb shell input keyevent KEYCODE_WAKEUP
adb shell am force-stop com.termux >/dev/null 2>&1
adb shell setprop log.tag.TermuxTsSecure DEBUG
echo "log.tag.TermuxTsSecure=$(adb shell getprop log.tag.TermuxTsSecure)"
adb shell am start -n com.termux/.app.TermuxActivity >/dev/null
sleep 3
adb logcat -c >/dev/null 2>&1
if [ "$mode" = trace ]; then
  adb shell atrace -b 32768 -t 12 view gfx sched > "$out/atrace.txt" 2>"$out/atrace.err" &
  trace_pid=$!
  sleep 1
fi
# Termux starts fish; bash is needed so %s is expanded as a space by input text.
adb shell input text "bash"
adb shell input keyevent KEYCODE_ENTER
sleep 1
adb shell input text "bash%s/sdcard/Download/device-ts-ack.sh%s${w}%s${h}%s${n}%s${fps}%s8"
adb shell input keyevent KEYCODE_ENTER
sleep 4
adb exec-out screencap -p > "$out/screenshot-mid.png"
if [ "$mode" = trace ]; then
  wait $trace_pid
  adb exec-out screencap -p > "$out/screenshot-end.png"
fi
adb shell cat "/sdcard/Download/ts-ack-${w}x${h}.log" > "$out/producer.log"
adb logcat -d > "$out/logcat.txt"
echo "producer tail:"; tail -3 "$out/producer.log"
echo "screenshot: $out/screenshot-mid.png"
