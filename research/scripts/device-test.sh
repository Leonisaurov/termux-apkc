#!/usr/bin/env bash
# Run ONE complete device test under a single exclusive lease.
#
# A test is the whole sequence (install/verify APK, drive Termux, capture,
# pull logs), not one adb command. The lease is held for the child script's
# entire lifetime, so two agents cannot interleave commands from different
# tests.
#
# Usage:
#   APK_PATH=build/app.apk device-test.sh <test-name> <script> [args...]
#
# The child script may call adb freely; it must NOT call this wrapper again
# (nested leases are refused by the lease file).
set -euo pipefail
if [ $# -lt 2 ]; then
    echo "usage: APK_PATH=... $0 <test-name> <script> [args...]" >&2
    exit 2
fi

name=$1
script=$2
shift 2

lock=/tmp/opencode/termux-device.lock
lease=/tmp/opencode/termux-device.lease
log=/tmp/opencode/termux-device-tests.log

exec 9>"$lock"
if ! flock -w 1800 9; then
    echo "device-test: device busy (timeout)" >&2
    exit 75
fi
if [ -e "$lease" ]; then
    echo "device-test: lease already held: $(cat "$lease")" >&2
    exit 75
fi

sha=""
if [ -n "${APK_PATH:-}" ] && [ -f "$APK_PATH" ]; then
    sha=$(sha256sum "$APK_PATH" | cut -d' ' -f1)
fi
{
    echo "owner=$$"
    echo "test=$name"
    echo "start=$(date -Is)"
    echo "apk=${APK_PATH:-unknown}"
    echo "sha256=${sha:-unknown}"
} > "$lease"
printf 'START %s test=%s apk=%s\n' "$(date -Is)" "$name" "${sha:-unknown}" >> "$log"

rc=0
cleanup() {
    printf 'END   %s test=%s rc=%s\n' "$(date -Is)" "$name" "$rc" >> "$log"
    rm -f "$lease"
}
trap cleanup EXIT

set +e
bash "$script" "$@"
rc=$?
exit "$rc"
