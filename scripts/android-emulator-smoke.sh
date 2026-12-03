#!/usr/bin/env bash
set -euo pipefail

package=com.termux
activity=com.termux/.app.TermuxActivity
artifact_dir="${ANDROID_SMOKE_ARTIFACT_DIR:-${RUNNER_TEMP:-/tmp}/termux-android-smoke}"
mkdir -p "$artifact_dir"
log_file="$artifact_dir/logcat.txt"
window_file="$artifact_dir/window.xml"
screenshot_file="$artifact_dir/second-session.png"

capture_window() {
    adb shell uiautomator dump /sdcard/termux-window.xml >/dev/null
    adb shell cat /sdcard/termux-window.xml > "$window_file"
}

toggle_sessions_drawer() {
    capture_window || true
    local point
    point=$(python3 - "$window_file" <<'PY'
import sys
import xml.etree.ElementTree as ET
import re

root = ET.parse(sys.argv[1]).getroot()
for node in root.iter("node"):
    if node.attrib.get("text") == "☰":
        left, top, right, bottom = map(int, re.findall(r"\d+", node.attrib["bounds"]))
        print((left + right) // 2, (top + bottom) // 2)
        break
PY
) || true
    [ -n "$point" ] || fail_with_diagnostics
    local x y
    read -r x y <<< "$point"
    adb shell input tap "$x" "$y"
}

dump_screenshot() {
    adb exec-out screencap -p > "$screenshot_file" || true
}

fail_with_diagnostics() {
    trap - EXIT
    adb logcat -d -v threadtime > "$log_file" || true
    dump_screenshot
    echo "Android smoke test failed. Captured logcat and screenshot under $artifact_dir." >&2
    exit 1
}
trap 'status=$?; if [ "$status" -ne 0 ]; then fail_with_diagnostics; fi' EXIT

adb logcat -c
adb shell am start -W -n "$activity"

# Wait for the first shell's accessibility text, then send a marker through the actual terminal.
terminal_point=""
for _ in $(seq 1 30); do
    capture_window || true
    terminal_point=$(python3 - "$window_file" <<'PY'
import sys
import xml.etree.ElementTree as ET
import re

root = ET.parse(sys.argv[1]).getroot()
for node in root.iter("node"):
    if node.attrib.get("resource-id", "").endswith(":id/terminal_view") and node.attrib.get("text", "").strip():
        left, top, right, bottom = map(int, re.findall(r"\d+", node.attrib["bounds"]))
        print((left + right) // 2, (top + bottom) // 2)
        break
PY
) || true
    [ -n "$terminal_point" ] && break
    sleep 2
done
[ -n "$terminal_point" ] || fail_with_diagnostics

# Use the bounds reported by accessibility so the test does not depend on a fixed emulator size.
read -r terminal_x terminal_y <<< "$terminal_point"
adb shell input tap "$terminal_x" "$terminal_y"
adb shell input text 'echo%sFIRST_SESSION_READY'
adb shell input keyevent 66

first_ready=false
for _ in $(seq 1 20); do
    sleep 1
    capture_window || true
    if grep -q 'FIRST_SESSION_READY' "$window_file"; then first_ready=true; break; fi
done
[ "$first_ready" = true ] || fail_with_diagnostics

# Open the sessions drawer with its accessible DRAWER extra key, then click New session by ID.
toggle_sessions_drawer
new_session_point=""
for _ in $(seq 1 10); do
    sleep 1
    capture_window || true
    new_session_point=$(python3 - "$window_file" <<'PY'
import sys
import xml.etree.ElementTree as ET

root = ET.parse(sys.argv[1]).getroot()
for node in root.iter("node"):
    if node.attrib.get("resource-id", "").endswith(":id/new_session_button"):
        import re
        left, top, right, bottom = map(int, re.findall(r"\d+", node.attrib["bounds"]))
        print((left + right) // 2, (top + bottom) // 2)
        break
PY
) || true
    [ -n "$new_session_point" ] && break
done
[ -n "$new_session_point" ] || fail_with_diagnostics
read -r button_x button_y <<< "$new_session_point"
adb shell input tap "$button_x" "$button_y"

# Confirm that the drawer actually contains a second top-level session before checking its screen.
toggle_sessions_drawer
second_session_row_point=""
for _ in $(seq 1 10); do
    sleep 1
    capture_window || true
    second_session_row_point=$(python3 - "$window_file" <<'PY'
import sys
import xml.etree.ElementTree as ET
import re

root = ET.parse(sys.argv[1]).getroot()
for node in root.iter("node"):
    if node.attrib.get("resource-id", "").endswith(":id/session_title") and "[2]" in node.attrib.get("text", ""):
        left, top, right, bottom = map(int, re.findall(r"\d+", node.attrib["bounds"]))
        print((left + right) // 2, (top + bottom) // 2)
        break
PY
    ) || true
    [ -n "$second_session_row_point" ] && break
done
[ -n "$second_session_row_point" ] || fail_with_diagnostics
read -r second_row_x second_row_y <<< "$second_session_row_point"
adb shell input tap "$second_row_x" "$second_row_y"

# A successful second terminal must render and execute shell input, not just create a session row.
second_ready=false
for _ in $(seq 1 30); do
    sleep 1
    capture_window || true
    terminal_point=$(python3 - "$window_file" <<'PY'
import sys
import xml.etree.ElementTree as ET
import re

root = ET.parse(sys.argv[1]).getroot()
for node in root.iter("node"):
    if node.attrib.get("resource-id", "").endswith(":id/terminal_view"):
        left, top, right, bottom = map(int, re.findall(r"\d+", node.attrib.get("bounds", "")))
        print((left + right) // 2, (top + bottom) // 2)
        break
PY
) || true
    if [ -n "$terminal_point" ]; then
        read -r terminal_x terminal_y <<< "$terminal_point"
        adb shell input tap "$terminal_x" "$terminal_y"
        adb shell input text 'echo%sSECOND_SESSION_READY'
        adb shell input keyevent 66
        sleep 1
        capture_window || true
        if grep -q 'SECOND_SESSION_READY' "$window_file"; then
            second_ready=true
            break
        fi
    fi
done
[ "$second_ready" = true ] || fail_with_diagnostics

if adb logcat -d -v threadtime | grep 'FATAL EXCEPTION' > "$artifact_dir/crash.txt"; then
    cat "$artifact_dir/crash.txt" >&2
    fail_with_diagnostics
fi

dump_screenshot
adb logcat -d -v threadtime > "$log_file"
echo "Both the first and second Termux sessions accepted input and rendered their output."
