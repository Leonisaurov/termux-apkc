#!/usr/bin/env sh
# Research-only debuggable build. Mirrors sources/termux-apkc/scripts/build.sh
# and adds android:debuggable="true" after the manifest is staged.
set -eu
ROOT=${TERMUX_APKC_ROOT:-"$HOME/Develop/Research/termux-graphics-research/sources/termux-apkc"}
PYTHON=${PYTHON:-python3}
APKC=${APKC:-apkc}
APKC_DEPS=${APKC_DEPS:-apkc-deps}
APK_KEYSTORE=${APK_KEYSTORE:-"$ROOT/.termux-apkc/termux-app/app/testkey_untrusted.jks"}
APK_STOREPASS=${APK_STOREPASS:-xrj45yWGLbsO7W0v}
APK_KEYALIAS=${APK_KEYALIAS:-alias}
HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)

cd "$ROOT"
"$PYTHON" scripts/prepare.py
"$APKC_DEPS" --project "$ROOT" sync
"$PYTHON" scripts/ensure_startup_metadata.py "$ROOT/AndroidManifest.xml"
"$PYTHON" scripts/prepare.py --native-only
"$PYTHON" "$HERE/make-manifest-debuggable.py" "$ROOT/AndroidManifest.xml"
"$APKC" build --keystore "$APK_KEYSTORE" --storepass "$APK_STOREPASS" --keyalias "$APK_KEYALIAS"
