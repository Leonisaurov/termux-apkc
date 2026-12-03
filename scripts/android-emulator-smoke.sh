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

terminal_pane_points() {
    python3 - "$window_file" <<'PY'
import sys
import xml.etree.ElementTree as ET
import re

root = ET.parse(sys.argv[1]).getroot()
panes = []
for node in root.iter("node"):
    if node.attrib.get("resource-id", "").endswith(":id/terminal_view"):
        left, top, right, bottom = map(int, re.findall(r"\d+", node.attrib["bounds"]))
        panes.append((node.attrib.get("focused") == "true", (left + right) // 2, (top + bottom) // 2))
if len(panes) == 2:
    panes.sort(key=lambda pane: pane[1])
    focused = [pane for pane in panes if pane[0]]
    current = focused[0] if len(focused) == 1 else panes[1]
    other = panes[0] if current is panes[1] else panes[1]
    print(current[1], current[2], other[1], other[2])
PY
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

# Create a vertical split with the default shortcut (Ctrl+Alt+Shift+V), then move focus to
# the other pane while the soft keyboard is open. The IME must remain visible across that
# focus handoff instead of hiding and being shown again by the newly focused terminal.
adb shell input keycombination 113 57 59 50
split_points=""
for _ in $(seq 1 15); do
    sleep 1
    capture_window || true
    split_points=$(terminal_pane_points) || true
    [ -n "$split_points" ] && break
done
[ -n "$split_points" ] || fail_with_diagnostics
read -r active_x active_y other_x other_y <<< "$split_points"

# Tapping the active pane opens the IME if creating the split left it closed.
adb shell input tap "$active_x" "$active_y"
sleep 1
capture_window || true
split_points=$(terminal_pane_points) || true
[ -n "$split_points" ] || fail_with_diagnostics
read -r active_x active_y other_x other_y <<< "$split_points"
if adb logcat -d -v threadtime | grep 'FATAL EXCEPTION' > "$artifact_dir/crash.txt"; then
    cat "$artifact_dir/crash.txt" >&2
    fail_with_diagnostics
fi
adb logcat -c
adb shell input tap "$other_x" "$other_y"
sleep 1
capture_window || true
python3 - "$window_file" "$other_x" "$other_y" <<'PY' || fail_with_diagnostics
import sys
import xml.etree.ElementTree as ET
import re

root = ET.parse(sys.argv[1]).getroot()
panes = []
screen_height = 0
for node in root.iter("node"):
    bounds = list(map(int, re.findall(r"\d+", node.attrib.get("bounds", ""))))
    if len(bounds) == 4 and node.attrib.get("resource-id") == "android:id/content":
        screen_height = bounds[3]
    if node.attrib.get("resource-id", "").endswith(":id/terminal_view") and len(bounds) == 4:
        left, top, right, bottom = bounds
        panes.append((node.attrib.get("focused") == "true", (left + right) // 2,
                      (top + bottom) // 2, bottom))
if len(panes) != 2:
    raise SystemExit("Expected both split terminal panes after focus switch")
target_x, target_y = int(sys.argv[2]), int(sys.argv[3])
focused = [pane for pane in panes if pane[0]]
if len(focused) != 1 or abs(focused[0][1] - target_x) > 10 or abs(focused[0][2] - target_y) > 10:
    raise SystemExit("The touched pane did not become the focused terminal")
if screen_height == 0 or max(pane[3] for pane in panes) >= screen_height * 0.78:
    raise SystemExit("The soft keyboard was hidden after switching pane focus")
PY

if adb logcat -d -v threadtime | grep -E 'ImeTracker.*onRequestHide' > "$artifact_dir/ime-hide.txt"; then
    echo "The IME requested a hide while focus moved between split panes." >&2
    fail_with_diagnostics
fi
adb shell input text 'echo%sSECOND_PANEL_READY'
adb shell input keyevent 66
sleep 1
capture_window || true
grep -q 'SECOND_PANEL_READY' "$window_file" || fail_with_diagnostics

if adb logcat -d -v threadtime | grep 'FATAL EXCEPTION' > "$artifact_dir/crash.txt"; then
    cat "$artifact_dir/crash.txt" >&2
    fail_with_diagnostics
fi

dump_screenshot
adb logcat -d -v threadtime > "$log_file"
echo "Both sessions rendered output, and switching split-pane focus kept the keyboard visible."
