#!/usr/bin/env sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
PYTHON=${PYTHON:-python3}
APKC=${APKC:-apkc}
APKC_DEPS=${APKC_DEPS:-apkc-deps}
APK_KEYSTORE=${APK_KEYSTORE:-"$ROOT/.termux-apkc/termux-app/app/testkey_untrusted.jks"}
APK_STOREPASS=${APK_STOREPASS:-xrj45yWGLbsO7W0v}
APK_KEYALIAS=${APK_KEYALIAS:-alias}

command -v "$APKC" >/dev/null 2>&1 || { echo "No encuentro apkc. Define APKC=/ruta/al/binario." >&2; exit 1; }
command -v "$PYTHON" >/dev/null 2>&1 || { echo "No encuentro Python 3." >&2; exit 1; }
if ! command -v "$APKC_DEPS" >/dev/null 2>&1; then
    echo "No encuentro apkc-deps. Instala Leonisaurov/apkc-deps y define APKC_DEPS si está en otra ruta." >&2
    exit 1
fi

"$PYTHON" "$ROOT/scripts/prepare.py"
# Offline builds use the committed Maven bundle; local builds keep the normal online sync.
if [ "${APKC_DEPS_OFFLINE:-0}" = "1" ]; then
    # A blackholed proxy makes any accidental HTTP attempt fail fast instead of hanging.
    http_proxy=http://127.0.0.1:9 https_proxy=http://127.0.0.1:9 \
    HTTP_PROXY=http://127.0.0.1:9 HTTPS_PROXY=http://127.0.0.1:9 \
        "$APKC_DEPS" --project "$ROOT" sync --offline
else
    "$APKC_DEPS" --project "$ROOT" sync
fi
"$PYTHON" "$ROOT/scripts/ensure_startup_metadata.py" "$ROOT/AndroidManifest.xml"
"$PYTHON" "$ROOT/scripts/prepare.py" --native-only
"$APKC" build --keystore "$APK_KEYSTORE" --storepass "$APK_STOREPASS" --keyalias "$APK_KEYALIAS"
