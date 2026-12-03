#!/usr/bin/env python3
"""Stage pinned Termux sources in apkc's single-project layout."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parent.parent
LOCAL_GROUP = "com.termux.apkc.local"
ANDROID_NS = "http://schemas.android.com/apk/res/android"
ET.register_namespace("android", ANDROID_NS)
ET.register_namespace("tools", "http://schemas.android.com/tools")

MODULES = (
    ("termux-shared", "com.termux.shared"),
    ("terminal-emulator", "com.termux.emulator"),
    ("terminal-view", "com.termux.view"),
)


def run(args: list[str], cwd: Path | None = None) -> str:
    proc = subprocess.run(args, cwd=cwd, check=True, text=True, stdout=subprocess.PIPE)
    return proc.stdout.strip()


def read_pins() -> dict[str, str]:
    pins = {}
    for line in (ROOT / "UPSTREAMS.lock").read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            pins[key.strip()] = value.strip()
    return pins


def checkout_upstream(name: str, repository: str, commit: str) -> Path:
    work = ROOT / ".termux-apkc"
    checkout = work / name
    url = repository.rstrip("/") + ".git"
    work.mkdir(parents=True, exist_ok=True)
    if not (checkout / ".git").exists():
        run(["git", "clone", "--filter=blob:none", url, str(checkout)])
    have = subprocess.run(["git", "-C", str(checkout), "cat-file", "-e", f"{commit}^{{commit}}"],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
    if not have:
        run(["git", "-C", str(checkout), "fetch", "--depth", "1", url, commit])
    run(["git", "-C", str(checkout), "checkout", "--detach", commit])
    actual = run(["git", "-C", str(checkout), "rev-parse", "HEAD"])
    if actual != commit:
        raise RuntimeError(f"Termux checkout {actual} does not match pinned commit {commit}")
    return checkout


def copy_tree(source: Path, destination: Path, overwrite: bool = False) -> None:
    if not source.exists():
        return
    for src in source.rglob("*"):
        if not src.is_file():
            continue
        dst = destination / src.relative_to(source)
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.exists() and dst.read_bytes() != src.read_bytes() and not overwrite:
            raise RuntimeError(f"Conflicting staged file: {dst.relative_to(ROOT)}")
        shutil.copy2(src, dst)


def clean_stage() -> None:
    for name in ("src", "res", "assets", "jar", "lib"):
        path = ROOT / name
        if path.exists():
            shutil.rmtree(path)
        path.mkdir(parents=True)
    build = ROOT / "build"
    if build.exists():
        shutil.rmtree(build)


def source_version(upstream: Path) -> tuple[str, str, int, int, int]:
    gradle = (upstream / "app/build.gradle").read_text()
    props = (upstream / "gradle.properties").read_text()
    version_code = int(re.search(r"versionCode\s+(\d+)", gradle).group(1))
    version_name = re.search(r'versionName\s+"([^"$]+)"', gradle).group(1)
    min_sdk = int(re.search(r"(?m)^minSdkVersion=(\d+)", props).group(1))
    target_sdk = int(re.search(r"(?m)^targetSdkVersion=(\d+)", props).group(1))
    compile_sdk = int(re.search(r"(?m)^compileSdkVersion=(\d+)", props).group(1))
    return version_name, str(version_code), min_sdk, target_sdk, compile_sdk


def render_manifest(upstream: Path, min_sdk_override: int | None = None) -> None:
    source = upstream / "app/src/main/AndroidManifest.xml"
    tree = ET.parse(source)
    root = tree.getroot()
    root.set("package", "com.termux")
    version_name, version_code, min_sdk, target_sdk, _ = source_version(upstream)
    if min_sdk_override is not None:
        min_sdk = max(min_sdk, min_sdk_override)
    root.set(f"{{{ANDROID_NS}}}versionCode", version_code)
    root.set(f"{{{ANDROID_NS}}}versionName", version_name)
    uses_sdk = ET.Element("uses-sdk", {
        f"{{{ANDROID_NS}}}minSdkVersion": str(min_sdk),
        f"{{{ANDROID_NS}}}targetSdkVersion": str(target_sdk),
    })
    root.insert(0, uses_sdk)
    substitutions = {
        "${TERMUX_PACKAGE_NAME}": "com.termux",
        "${TERMUX_APP_NAME}": "Termux",
        "${TERMUX_API_APP_NAME}": "Termux:API",
        "${TERMUX_BOOT_APP_NAME}": "Termux:Boot",
        "${TERMUX_FLOAT_APP_NAME}": "Termux:Float",
        "${TERMUX_STYLING_APP_NAME}": "Termux:Styling",
        "${TERMUX_TASKER_APP_NAME}": "Termux:Tasker",
        "${TERMUX_WIDGET_APP_NAME}": "Termux:Widget",
        "${applicationId}": "com.termux",
    }
    for node in root.iter():
        for key, value in list(node.attrib.items()):
            for token, replacement in substitutions.items():
                value = value.replace(token, replacement)
            node.set(key, value)
    ET.indent(tree, space="    ")
    tree.write(ROOT / "AndroidManifest.xml", encoding="utf-8", xml_declaration=True)


def module_resource_symbols(res_dir: Path) -> list[tuple[str, str, str]]:
    symbols: set[tuple[str, str, str]] = set()
    for folder in sorted(p for p in res_dir.iterdir() if p.is_dir()):
        kind = folder.name.split("-", 1)[0]
        if kind.startswith("values"):
            for xml in sorted(folder.glob("*.xml")):
                try:
                    doc = ET.parse(xml).getroot()
                except ET.ParseError as exc:
                    raise RuntimeError(f"Invalid Android resource {xml}: {exc}") from exc
                for item in doc:
                    tag = item.tag.rsplit("}", 1)[-1]
                    name = item.get("name")
                    if tag == "public":
                        continue
                    if tag == "declare-styleable" and name:
                        symbols.add(("styleable", name, "int[]"))
                        for attr in item:
                            attr_name = attr.get("name")
                            if attr_name:
                                clean = attr_name.replace("android:", "android_").replace(":", "_")
                                symbols.add(("styleable", f"{name}_{clean}", "int"))
                    elif name:
                        resource_type = item.get("type") if tag == "item" else tag
                        if resource_type:
                            symbols.add((resource_type, name, "int"))
                for ident in re.findall(r"@\+id/([A-Za-z0-9_]+)", xml.read_text()):
                    symbols.add(("id", ident, "int"))
        else:
            for resource in sorted(p for p in folder.iterdir() if p.is_file()):
                name = resource.name.split(".", 1)[0]
                symbols.add((kind, name, "int"))
                if resource.suffix.lower() == ".xml":
                    for ident in re.findall(r"@\+id/([A-Za-z0-9_]+)", resource.read_text()):
                        symbols.add(("id", ident, "int"))
    return sorted(symbols)


def local_module_aar(upstream: Path, module: str, package: str, version: str) -> None:
    module_root = upstream / module / "src/main"
    res_dir = module_root / "res"
    manifest_src = module_root / "AndroidManifest.xml"
    if manifest_src.exists():
        root = ET.parse(manifest_src).getroot()
    else:
        root = ET.Element("manifest")
    root.set("package", package)
    if not root.tag.startswith("{"):
        tree = ET.ElementTree(root)
    else:
        tree = ET.ElementTree(root)
    ET.indent(tree, space="    ")
    from xml.etree.ElementTree import tostring
    manifest_bytes = tostring(root, encoding="utf-8", xml_declaration=True)

    symbols = module_resource_symbols(res_dir) if res_dir.exists() else []
    rtxt = "".join(f"{kind} {resource_type} {name} 0x7f010000\n"
                   for resource_type, name, kind in symbols)
    artifact = module
    group_path = Path(*LOCAL_GROUP.split("."))
    maven_dir = Path.home() / ".m2/repository" / group_path / artifact / version
    maven_dir.mkdir(parents=True, exist_ok=True)
    aar_path = maven_dir / f"{artifact}-{version}.aar"
    with zipfile.ZipFile(aar_path, "w", compression=zipfile.ZIP_DEFLATED) as aar:
        aar.writestr("AndroidManifest.xml", manifest_bytes)
        aar.writestr("R.txt", rtxt)
        if res_dir.exists():
            for file in sorted(p for p in res_dir.rglob("*") if p.is_file()):
                aar.write(file, "res/" + file.relative_to(res_dir).as_posix())
    pom = f'''<?xml version="1.0" encoding="UTF-8"?>
<project xmlns="http://maven.apache.org/POM/4.0.0">
  <modelVersion>4.0.0</modelVersion>
  <groupId>{LOCAL_GROUP}</groupId>
  <artifactId>{artifact}</artifactId>
  <version>{version}</version>
  <packaging>aar</packaging>
</project>
'''
    (maven_dir / f"{artifact}-{version}.pom").write_text(pom)


def copy_bootstraps(upstream: Path, lock: dict, ndk_build: str) -> None:
    version = lock["version"]
    cpp_dir = upstream / "app/src/main/cpp"
    for generated in (ROOT / ".termux-apkc/native", ROOT / ".termux-apkc/native-libs"):
        if generated.exists():
            shutil.rmtree(generated)
    for arch, expected in lock["files"].items():
        target = cpp_dir / f"bootstrap-{arch}.zip"
        if not target.exists() or hashlib.sha256(target.read_bytes()).hexdigest() != expected:
            repo = lock.get("repository", "https://github.com/termux/termux-packages")
            release = urllib.parse.quote(lock["release"], safe="-._")
            url = f"{repo.rstrip('/')}/releases/download/{release}/bootstrap-{arch}.zip"
            print(f"Descargando bootstrap {arch}", file=sys.stderr)
            with urllib.request.urlopen(url) as response, target.open("wb") as output:
                shutil.copyfileobj(response, output)
        actual = hashlib.sha256(target.read_bytes()).hexdigest()
        if actual != expected:
            raise RuntimeError(f"SHA-256 incorrecto para bootstrap-{arch}.zip: {actual}")

    modules = (
        ("bootstrap", cpp_dir, cpp_dir / "Android.mk"),
        ("terminal-emulator", upstream / "terminal-emulator/src/main/jni",
         upstream / "terminal-emulator/src/main/jni/Android.mk"),
        ("termux-shared", upstream / "termux-shared/src/main/cpp",
         upstream / "termux-shared/src/main/cpp/Android.mk"),
    )
    abi_list = "arm64-v8a,armeabi-v7a,x86_64,x86"
    for label, folder, makefile in modules:
        if not makefile.exists():
            continue
        out = ROOT / ".termux-apkc/native" / label
        # Keep ndk-build module outputs isolated. Reusing NDK_LIBS_OUT makes
        # each successive invocation replace the libraries from earlier ones.
        libs = ROOT / ".termux-apkc/native-libs" / label
        out.mkdir(parents=True, exist_ok=True)
        libs.mkdir(parents=True, exist_ok=True)
        # ndk-build adds the "lib" prefix to LOCAL_MODULE. The upstream
        # Termux makefiles already include that prefix for two modules, which
        # otherwise produces liblibtermux*.so and breaks System.loadLibrary().
        makefile_text = makefile.read_text()
        fixed_makefile_text = re.sub(
            r"(?m)^(\s*LOCAL_MODULE\s*:?=\s*)lib(termux(?:-bootstrap)?)\s*$",
            r"\1\2",
            makefile_text,
        )
        if fixed_makefile_text != makefile_text:
            makefile.write_text(fixed_makefile_text)
        command = [ndk_build, f"NDK_PROJECT_PATH={folder}", f"APP_BUILD_SCRIPT={makefile}",
                   f"NDK_OUT={out}", f"NDK_LIBS_OUT={libs}", f"APP_ABI={abi_list}",
                   "APP_PLATFORM=android-21"]
        application_mk = folder / "Application.mk"
        if application_mk.exists():
            command.append(f"NDK_APPLICATION_MK={application_mk}")
        output = run(command)
        if output:
            print(f"[ndk:{label}] {output}", file=sys.stderr)
    native_root = ROOT / ".termux-apkc/native-libs"
    staged = ROOT / "lib"
    for file in sorted(native_root.rglob("*.so")):
        # Some NDK revisions retain a duplicate prefix even after the makefile
        # module name is normalized. Match the basename expected by Android's
        # System.loadLibrary() contract before staging it in the APK.
        filename = file.name[3:] if file.name.startswith("liblib") else file.name
        target = staged / file.parent.name / filename
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(file, target)

    required = (
        "libtermux-bootstrap.so",
        "libtermux.so",
        "liblocal-socket.so",
    )
    missing = [
        f"lib/{abi}/{name}"
        for abi in abi_list.split(",")
        for name in required
        if not (staged / abi / name).is_file()
    ]
    if missing:
        found = sorted(path.relative_to(ROOT).as_posix() for path in staged.rglob("*.so"))
        detail = ", ".join(found) if found else "(no .so outputs)"
        raise RuntimeError("Native libraries missing after ndk-build: "
                           + ", ".join(missing) + "; found: " + detail)


def find_ndk_build() -> str:
    explicit = os.environ.get("NDK_BUILD")
    if explicit:
        return explicit
    for key in ("ANDROID_NDK_HOME", "ANDROID_NDK_ROOT"):
        value = os.environ.get(key)
        if value and (Path(value) / "ndk-build").exists():
            return str(Path(value) / "ndk-build")
    sdk = os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT")
    if sdk:
        candidates = sorted((Path(sdk) / "ndk").glob("*/ndk-build"))
        if candidates:
            return str(candidates[-1])
    found = shutil.which("ndk-build")
    if found:
        return found
    raise RuntimeError("No encuentro ndk-build. Instala Android NDK o define NDK_BUILD.")


def patch_pacman_support(path: Path) -> None:
    text = path.read_text()
    replacements = (
        ('        APT("apt");', '        APT("apt"),\n        PACMAN("pacman");'),
        ('        APT_ANDROID_5("apt-android-5");',
         '        APT_ANDROID_5("apt-android-5"),\n        PACMAN_ANDROID_7("pacman-android-7");'),
    )
    for old, new in replacements:
        if old not in text:
            raise RuntimeError(f"Cannot patch pacman bootstrap support in {path}")
        text = text.replace(old, new, 1)
    old_pacman_manager = '''    ///** Is {@link PackageManager#PACMAN} set as {@link #TERMUX_APP_PACKAGE_MANAGER}. */
    //public static boolean isAppPackageManagerPACMAN() {
    //    return PackageManager.PACMAN.equals(TERMUX_APP_PACKAGE_MANAGER);
    //}'''
    new_pacman_manager = '''    public static boolean isAppPackageManagerPACMAN() {
        return PackageManager.PACMAN.equals(TERMUX_APP_PACKAGE_MANAGER);
    }'''
    if old_pacman_manager in text:
        text = text.replace(old_pacman_manager, new_pacman_manager, 1)
    old_pacman_variant = '''    ///** Is {@link PackageVariant#PACMAN_ANDROID_7} set as {@link #TERMUX_APP_PACKAGE_VARIANT}. */
    //public static boolean isAppPackageVariantTPACMANAndroid7() {
    //    return PackageVariant.PACMAN_ANDROID_7.equals(TERMUX_APP_PACKAGE_VARIANT);
    //}'''
    new_pacman_variant = '''    public static boolean isAppPackageVariantPACMANAndroid7() {
        return PackageVariant.PACMAN_ANDROID_7.equals(TERMUX_APP_PACKAGE_VARIANT);
    }'''
    if old_pacman_variant in text:
        text = text.replace(old_pacman_variant, new_pacman_variant, 1)
    path.write_text(text)


def patch_terminal_shortcuts(path: Path) -> None:
    text = path.read_text()
    marker = '''        if (keyCode == KeyEvent.KEYCODE_ENTER && !currentSession.isRunning()) {'''
    pane_shortcuts = '''        if (!mActivity.getProperties().areHardwareKeyboardShortcutsDisabled()) {
            if (e.getRepeatCount() == 0 && matchesConfiguredShortcut(e, "shortcut.next-session-key", "CTRL+ALT+RIGHT")) {
                mTermuxTerminalSessionActivityClient.switchToSession(true);
                return true;
            } else if (e.getRepeatCount() == 0 && matchesConfiguredShortcut(e, "shortcut.previous-session-key", "CTRL+ALT+LEFT")) {
                mTermuxTerminalSessionActivityClient.switchToSession(false);
                return true;
            }
            com.termux.app.terminal.TerminalPaneController panes = mActivity.getTerminalPaneController();
            if (panes != null) {
                if (e.getRepeatCount() == 0 && matchesConfiguredShortcut(e, "shortcut.split-pane-vertical-key", "CTRL+ALT+SHIFT+V")) {
                    mTermuxTerminalSessionActivityClient.splitPane(android.widget.LinearLayout.HORIZONTAL);
                    return true;
                } else if (e.getRepeatCount() == 0 && matchesConfiguredShortcut(e, "shortcut.split-pane-horizontal-key", "CTRL+ALT+SHIFT+H")) {
                    mTermuxTerminalSessionActivityClient.splitPane(android.widget.LinearLayout.VERTICAL);
                    return true;
                } else if (e.getRepeatCount() == 0 && matchesConfiguredShortcut(e, "shortcut.close-pane-key", "CTRL+ALT+W")) {
                    mTermuxTerminalSessionActivityClient.closeActivePane();
                    return true;
                } else if (matchesConfiguredShortcut(e, "shortcut.focus-pane-left-key", "ALT+LEFT")) {
                    return panes.focusDirection(KeyEvent.KEYCODE_DPAD_LEFT);
                } else if (matchesConfiguredShortcut(e, "shortcut.focus-pane-right-key", "ALT+RIGHT")) {
                    return panes.focusDirection(KeyEvent.KEYCODE_DPAD_RIGHT);
                } else if (matchesConfiguredShortcut(e, "shortcut.focus-pane-up-key", "ALT+UP")) {
                    return panes.focusDirection(KeyEvent.KEYCODE_DPAD_UP);
                } else if (matchesConfiguredShortcut(e, "shortcut.focus-pane-down-key", "ALT+DOWN")) {
                    return panes.focusDirection(KeyEvent.KEYCODE_DPAD_DOWN);
                } else if (e.getRepeatCount() == 0 && matchesConfiguredShortcut(e, "shortcut.move-pane-left-key", "ALT+SHIFT+LEFT")) {
                    return panes.moveActivePane(KeyEvent.KEYCODE_DPAD_LEFT);
                } else if (e.getRepeatCount() == 0 && matchesConfiguredShortcut(e, "shortcut.move-pane-right-key", "ALT+SHIFT+RIGHT")) {
                    return panes.moveActivePane(KeyEvent.KEYCODE_DPAD_RIGHT);
                } else if (e.getRepeatCount() == 0 && matchesConfiguredShortcut(e, "shortcut.move-pane-up-key", "ALT+SHIFT+UP")) {
                    return panes.moveActivePane(KeyEvent.KEYCODE_DPAD_UP);
                } else if (e.getRepeatCount() == 0 && matchesConfiguredShortcut(e, "shortcut.move-pane-down-key", "ALT+SHIFT+DOWN")) {
                    return panes.moveActivePane(KeyEvent.KEYCODE_DPAD_DOWN);
                } else if (matchesConfiguredShortcut(e, "shortcut.resize-pane-left-key", "CTRL+ALT+SHIFT+LEFT")) {
                    return panes.resizeActive(KeyEvent.KEYCODE_DPAD_LEFT);
                } else if (matchesConfiguredShortcut(e, "shortcut.resize-pane-right-key", "CTRL+ALT+SHIFT+RIGHT")) {
                    return panes.resizeActive(KeyEvent.KEYCODE_DPAD_RIGHT);
                } else if (matchesConfiguredShortcut(e, "shortcut.resize-pane-up-key", "CTRL+ALT+SHIFT+UP")) {
                    return panes.resizeActive(KeyEvent.KEYCODE_DPAD_UP);
                } else if (matchesConfiguredShortcut(e, "shortcut.resize-pane-down-key", "CTRL+ALT+SHIFT+DOWN")) {
                    return panes.resizeActive(KeyEvent.KEYCODE_DPAD_DOWN);
                }
            }
        }

'''
    if marker not in text:
        raise RuntimeError(f"Cannot locate terminal key dispatch in {path}")
    text = text.replace(marker, pane_shortcuts + marker, 1)
    marker = "    public void changeFontSize(boolean increase) {"
    helper = '''    private boolean matchesConfiguredShortcut(KeyEvent event, String property, String defaultBinding) {
        String binding = mActivity.getProperties().getPropertyValue(property, null, true);
        if (binding == null || binding.trim().isEmpty()) binding = defaultBinding;
        if (binding == null || binding.trim().isEmpty()) return false;
        String[] parts = binding.toUpperCase(java.util.Locale.ROOT).replace("KEYCODE_", "").split("\\\\+");
        boolean ctrl = false, alt = false, shift = false;
        String key = null;
        for (String part : parts) {
            String token = part.trim();
            if (token.equals("CTRL") || token.equals("CONTROL")) ctrl = true;
            else if (token.equals("ALT")) alt = true;
            else if (token.equals("SHIFT")) shift = true;
            else key = token;
        }
        if (key == null || event.isCtrlPressed() != ctrl || event.isAltPressed() != alt || event.isShiftPressed() != shift) return false;
        if (key.equals("RIGHT")) key = "DPAD_RIGHT";
        if (key.equals("LEFT")) key = "DPAD_LEFT";
        if (key.equals("UP")) key = "DPAD_UP";
        if (key.equals("DOWN")) key = "DPAD_DOWN";
        return event.getKeyCode() == KeyEvent.keyCodeFromString("KEYCODE_" + key);
    }

    private void applyConfiguredDefaultFontSize() {
        String value = mActivity.getProperties().getPropertyValue("terminal-font-size", null, true);
        if (value == null) return;
        try {
            int size = Integer.parseInt(value.trim());
            if (size >= 4 && size <= 72) {
                for (com.termux.view.TerminalView view : mActivity.getTerminalViews()) view.setTextSize(size);
            }
        } catch (NumberFormatException ignored) { }
    }

'''
    if marker not in text:
        raise RuntimeError(f"Cannot add terminal settings helpers in {path}")
    text = text.replace(marker, helper + marker, 1)
    text = text.replace("        mActivity.getTerminalView().setTextSize(mActivity.getPreferences().getFontSize());",
                        "        for (com.termux.view.TerminalView view : mActivity.getTerminalViews()) view.setTextSize(mActivity.getPreferences().getFontSize());\n        applyConfiguredDefaultFontSize();", 1)
    path.write_text(text)


def patch_terminal_properties(constants_path: Path, shared_path: Path) -> None:
    constants = constants_path.read_text()
    old = '    public static final String KEY_SHORTCUT_RENAME_SESSION =  "shortcut.rename-session"; // Default: "shortcut.rename-session"'
    new = old + '''
    public static final String KEY_SHORTCUT_NEXT_SESSION_KEY = "shortcut.next-session-key";
    public static final String KEY_SHORTCUT_PREVIOUS_SESSION_KEY = "shortcut.previous-session-key";
    public static final String KEY_SHORTCUT_SPLIT_PANE_VERTICAL_KEY = "shortcut.split-pane-vertical-key";
    public static final String KEY_SHORTCUT_SPLIT_PANE_HORIZONTAL_KEY = "shortcut.split-pane-horizontal-key";
    public static final String KEY_SHORTCUT_CLOSE_PANE_KEY = "shortcut.close-pane-key";
    public static final String KEY_SHORTCUT_FOCUS_PANE_LEFT_KEY = "shortcut.focus-pane-left-key";
    public static final String KEY_SHORTCUT_FOCUS_PANE_RIGHT_KEY = "shortcut.focus-pane-right-key";
    public static final String KEY_SHORTCUT_FOCUS_PANE_UP_KEY = "shortcut.focus-pane-up-key";
    public static final String KEY_SHORTCUT_FOCUS_PANE_DOWN_KEY = "shortcut.focus-pane-down-key";
    public static final String KEY_SHORTCUT_MOVE_PANE_LEFT_KEY = "shortcut.move-pane-left-key";
    public static final String KEY_SHORTCUT_MOVE_PANE_RIGHT_KEY = "shortcut.move-pane-right-key";
    public static final String KEY_SHORTCUT_MOVE_PANE_UP_KEY = "shortcut.move-pane-up-key";
    public static final String KEY_SHORTCUT_MOVE_PANE_DOWN_KEY = "shortcut.move-pane-down-key";
    public static final String KEY_SHORTCUT_RESIZE_PANE_LEFT_KEY = "shortcut.resize-pane-left-key";
    public static final String KEY_SHORTCUT_RESIZE_PANE_RIGHT_KEY = "shortcut.resize-pane-right-key";
    public static final String KEY_SHORTCUT_RESIZE_PANE_UP_KEY = "shortcut.resize-pane-up-key";
    public static final String KEY_SHORTCUT_RESIZE_PANE_DOWN_KEY = "shortcut.resize-pane-down-key";
    public static final String KEY_TERMINAL_FONT_SIZE = "terminal-font-size";'''
    if old not in constants:
        raise RuntimeError("Cannot add terminal properties to TermuxPropertyConstants")
    constants = constants.replace(old, new, 1)
    old = '''        KEY_VOLUME_KEYS_BEHAVIOUR
    ));'''
    new = '''        KEY_VOLUME_KEYS_BEHAVIOUR,
        KEY_SHORTCUT_NEXT_SESSION_KEY,
        KEY_SHORTCUT_PREVIOUS_SESSION_KEY,
        KEY_SHORTCUT_SPLIT_PANE_VERTICAL_KEY,
        KEY_SHORTCUT_SPLIT_PANE_HORIZONTAL_KEY,
        KEY_SHORTCUT_CLOSE_PANE_KEY,
        KEY_SHORTCUT_FOCUS_PANE_LEFT_KEY,
        KEY_SHORTCUT_FOCUS_PANE_RIGHT_KEY,
        KEY_SHORTCUT_FOCUS_PANE_UP_KEY,
        KEY_SHORTCUT_FOCUS_PANE_DOWN_KEY,
        KEY_SHORTCUT_MOVE_PANE_LEFT_KEY,
        KEY_SHORTCUT_MOVE_PANE_RIGHT_KEY,
        KEY_SHORTCUT_MOVE_PANE_UP_KEY,
        KEY_SHORTCUT_MOVE_PANE_DOWN_KEY,
        KEY_SHORTCUT_RESIZE_PANE_LEFT_KEY,
        KEY_SHORTCUT_RESIZE_PANE_RIGHT_KEY,
        KEY_SHORTCUT_RESIZE_PANE_UP_KEY,
        KEY_SHORTCUT_RESIZE_PANE_DOWN_KEY,
        KEY_TERMINAL_FONT_SIZE
    ));'''
    if old not in constants:
        raise RuntimeError("Cannot whitelist the added terminal properties")
    constants_path.write_text(constants.replace(old, new, 1))

    shared = shared_path.read_text()
    old = '''            case TermuxPropertyConstants.KEY_VOLUME_KEYS_BEHAVIOUR:
                return (String) getVolumeKeysBehaviourInternalPropertyValueFromValue(value);'''
    new = old + '''
            case TermuxPropertyConstants.KEY_SHORTCUT_NEXT_SESSION_KEY:
            case TermuxPropertyConstants.KEY_SHORTCUT_PREVIOUS_SESSION_KEY:
            case TermuxPropertyConstants.KEY_SHORTCUT_SPLIT_PANE_VERTICAL_KEY:
            case TermuxPropertyConstants.KEY_SHORTCUT_SPLIT_PANE_HORIZONTAL_KEY:
            case TermuxPropertyConstants.KEY_SHORTCUT_CLOSE_PANE_KEY:
            case TermuxPropertyConstants.KEY_SHORTCUT_FOCUS_PANE_LEFT_KEY:
            case TermuxPropertyConstants.KEY_SHORTCUT_FOCUS_PANE_RIGHT_KEY:
            case TermuxPropertyConstants.KEY_SHORTCUT_FOCUS_PANE_UP_KEY:
            case TermuxPropertyConstants.KEY_SHORTCUT_FOCUS_PANE_DOWN_KEY:
            case TermuxPropertyConstants.KEY_SHORTCUT_MOVE_PANE_LEFT_KEY:
            case TermuxPropertyConstants.KEY_SHORTCUT_MOVE_PANE_RIGHT_KEY:
            case TermuxPropertyConstants.KEY_SHORTCUT_MOVE_PANE_UP_KEY:
            case TermuxPropertyConstants.KEY_SHORTCUT_MOVE_PANE_DOWN_KEY:
            case TermuxPropertyConstants.KEY_SHORTCUT_RESIZE_PANE_LEFT_KEY:
            case TermuxPropertyConstants.KEY_SHORTCUT_RESIZE_PANE_RIGHT_KEY:
            case TermuxPropertyConstants.KEY_SHORTCUT_RESIZE_PANE_UP_KEY:
            case TermuxPropertyConstants.KEY_SHORTCUT_RESIZE_PANE_DOWN_KEY:
            case TermuxPropertyConstants.KEY_TERMINAL_FONT_SIZE:
                return value;'''
    if old not in shared:
        raise RuntimeError("Cannot parse the added terminal properties")
    shared_path.write_text(shared.replace(old, new, 1))


def patch_vsync_invalidate(root: Path) -> None:
    """A4: pace TerminalView screen updates on vsync, last pending frame wins.

    The decoder can publish 60 frames/s but invalidate() used to be called at arbitrary main-thread
    times, so the render thread started a frame at a random phase and only reached 34-36 fps. One
    Choreographer callback per frame coalesces those posts without touching TerminalSession.

    Frame pacing extends that callback: while a kitty video placement is live it re-posts itself on
    every vsync, so the compositor presents at 120 Hz and a 24 fps frame is held for five refreshes.
    The activity flag is fed by an atomic timestamp from the t=s receiver and an atomic placement
    flag from the emulator, so no shared mutable state is read across threads unsafely.
    """
    path = root / "src/com/termux/view/TerminalView.java"
    text = path.read_text()
    if "import android.view.Choreographer;" not in text:
        marker = "import android.view.HapticFeedbackConstants;"
        if marker not in text:
            raise RuntimeError("Cannot import Choreographer in TerminalView")
        text = text.replace(marker, "import android.view.Choreographer;\n" + marker, 1)
    marker = "    public void onScreenUpdated() {"
    helper = '''    /** A4: one pending redraw per vsync. The newest emulator state is drawn once per frame. */
    private boolean mPendingVsyncInvalidate;
    private boolean mVideoActiveNotified;

    /** The activity pins/unpins the window frame rate when live video starts or stops. */
    public interface FramePacingListener {
        void onVideoActiveChanged(boolean active);
    }
    private volatile FramePacingListener mFramePacingListener;

    public void setFramePacingListener(FramePacingListener listener) {
        mFramePacingListener = listener;
    }

    /** Receiver-driven: decoder worker stamps the last accepted t=s frame, atomically. */
    public boolean isVideoActive() {
        return com.termux.terminal.TsSecureFile.isVideoActive() && hasKittyPlacements();
    }

    /** Emulator-side atomic flag, safe to read from the vsync callback. */
    public boolean hasKittyPlacements() {
        TerminalEmulator emulator = mEmulator;
        return emulator != null && emulator.hasKittyPlacements();
    }

    private final Choreographer.FrameCallback mVsyncInvalidate = frameTimeNanos -> {
        mPendingVsyncInvalidate = false;
        invalidate();
        boolean active = isVideoActive();
        if (active != mVideoActiveNotified) {
            mVideoActiveNotified = active;
            FramePacingListener listener = mFramePacingListener;
            if (listener != null) {
                try {
                    listener.onVideoActiveChanged(active);
                } catch (Throwable ignored) {
                    // A listener failure must never kill the vsync chain.
                }
            }
        }
        // One draw per vsync while video is live. Nothing is posted when it is not, so an idle
        // terminal never keeps a 120 Hz redraw loop running.
        if (active) scheduleVsyncInvalidate();
    };

    private void scheduleVsyncInvalidate() {
        try {
            if (mPendingVsyncInvalidate) return;
            mPendingVsyncInvalidate = true;
            Choreographer.getInstance().postFrameCallback(mVsyncInvalidate);
        } catch (Throwable fallback) {
            // A view without a Looper (unit tests) keeps the old synchronous behaviour.
            mPendingVsyncInvalidate = false;
            invalidate();
        }
    }

'''
    if marker not in text:
        raise RuntimeError("Cannot install vsync invalidation in TerminalView")
    text = text.replace(marker, helper + marker, 1)
    old = '''        mEmulator.clearScrollCounter();
        invalidate();'''
    new = '''        mEmulator.clearScrollCounter();
        scheduleVsyncInvalidate();'''
    if old not in text:
        raise RuntimeError("Cannot redirect onScreenUpdated to the vsync loop")
    path.write_text(text.replace(old, new, 1))


def patch_frame_pacing(root: Path) -> None:
    """Pin the window to 120 fps only while a kitty video placement is live.

    API 30+ uses Window.setFrameRate; older APIs fall back to the 120 Hz display mode when one is
    advertised, and leave the display alone when it is not. Both hints are restored on teardown and
    when the vsync loop reports that video has stopped.
    """
    activity_path = root / "src/com/termux/app/TermuxActivity.java"
    text = activity_path.read_text()

    marker = "    TerminalView mTerminalView;"
    state = marker + '''
    // Frame pacing: the window is only pinned while the vsync loop reports live kitty video.
    private boolean mFrameRatePinned;
    private boolean mDisplayModePinned;
    private int mPreviousDisplayModeId = -1;
    /** Window.FRAME_RATE_COMPATIBILITY_DEFAULT; reflection keeps the pinned SDK stub happy. */
    private static final int FRAME_RATE_DEFAULT_VALUE = 0;
    private final com.termux.view.TerminalView.FramePacingListener mFramePacingListener =
        active -> {
            if (active) acquireFramePacing();
            else releaseFramePacing();
        };

    private boolean setWindowFrameRate(float fps) {
        try {
            java.lang.reflect.Method method = android.view.Window.class.getMethod(
                "setFrameRate", float.class, int.class);
            method.invoke(getWindow(), fps, FRAME_RATE_DEFAULT_VALUE);
            return true;
        } catch (Throwable ignored) {
            // Platform without the API 30 hint, or the stub SDK does not expose it.
            return false;
        }
    }

    private int displayModeId(android.view.Display.Mode mode) {
        try {
            return (Integer) android.view.Display.Mode.class.getMethod("getId").invoke(mode);
        } catch (Throwable ignored) {
            return -1;
        }
    }

    private synchronized void acquireFramePacing() {
        if (mFrameRatePinned || mDisplayModePinned) return;
        android.view.Window window = getWindow();
        if (window == null) return;
        if (android.os.Build.VERSION.SDK_INT >= 30 && setWindowFrameRate(120f)) {
            mFrameRatePinned = true;
            return;
        }
        if (android.os.Build.VERSION.SDK_INT >= 23) {
            try {
                android.view.Display display = getWindowManager().getDefaultDisplay();
                android.view.Display.Mode best = null;
                for (android.view.Display.Mode mode : display.getSupportedModes()) {
                    float hz = mode.getRefreshRate();
                    if (hz >= 119f && hz <= 121f && (best == null || hz > best.getRefreshRate()))
                        best = mode;
                }
                if (best != null) {
                    int id = displayModeId(best);
                    if (id >= 0) {
                        android.view.WindowManager.LayoutParams attrs = window.getAttributes();
                        mPreviousDisplayModeId = attrs.preferredDisplayModeId;
                        attrs.preferredDisplayModeId = id;
                        window.setAttributes(attrs);
                        mDisplayModePinned = true;
                    }
                }
            } catch (Throwable ignored) {
                // No 120 Hz mode, or the platform refused it: leave the user's display alone.
            }
        }
    }

    private synchronized void releaseFramePacing() {
        android.view.Window window = getWindow();
        if (window == null) return;
        if (mFrameRatePinned) {
            setWindowFrameRate(0f);
            mFrameRatePinned = false;
        }
        if (mDisplayModePinned) {
            try {
                android.view.WindowManager.LayoutParams attrs = window.getAttributes();
                attrs.preferredDisplayModeId = mPreviousDisplayModeId;
                window.setAttributes(attrs);
            } catch (Throwable ignored) {
                // The window is going away anyway.
            }
            mDisplayModePinned = false;
        }
    }
'''
    if marker not in text:
        raise RuntimeError("Cannot install frame pacing state in TermuxActivity")
    text = text.replace(marker, state, 1)

    for marker, replacement in (
        ("        mTerminalView.setTerminalViewClient(mTermuxTerminalViewClient);",
         "        mTerminalView.setTerminalViewClient(mTermuxTerminalViewClient);\n"
         "        mTerminalView.setFramePacingListener(mFramePacingListener);"),
        ("                    view.setTerminalViewClient(mTermuxTerminalViewClient);",
         "                    view.setTerminalViewClient(mTermuxTerminalViewClient);\n"
         "                    view.setFramePacingListener(mFramePacingListener);"),
        ("    public void onDestroy() {\n        super.onDestroy();",
         "    public void onDestroy() {\n        releaseFramePacing();\n        super.onDestroy();"),
    ):
        if marker not in text:
            raise RuntimeError("Cannot wire frame pacing in TermuxActivity: " + marker[:48])
        text = text.replace(marker, replacement, 1)
    activity_path.write_text(text)

    emulator_path = root / "src/com/termux/terminal/TerminalEmulator.java"
    emulator = emulator_path.read_text()
    marker = '''    /** See {@link #getKittyPlacementGeneration()}. */
    private long mKittyPlacementGeneration;'''
    replacement = marker + '''
    /** Atomic placement presence, readable from the vsync callback without a data race. */
    private final java.util.concurrent.atomic.AtomicBoolean mKittyPlacementsLive =
        new java.util.concurrent.atomic.AtomicBoolean(false);'''
    if marker not in emulator:
        raise RuntimeError("Cannot install placement flag in TerminalEmulator")
    emulator = emulator.replace(marker, replacement, 1)

    marker = '''    public long getKittyPlacementGeneration() {
        return mKittyPlacementGeneration;
    }
'''
    replacement = marker + '''
    /** Whether a kitty image/video placement is live. Safe to call off the terminal thread. */
    public boolean hasKittyPlacements() {
        return mKittyPlacementsLive.get();
    }
'''
    if marker not in emulator:
        raise RuntimeError("Cannot expose placement flag in TerminalEmulator")
    emulator = emulator.replace(marker, replacement, 1)

    marker = '''            mScreen.putKittyPlacement(placement, row);
            mKittyPlacementGeneration++;
            return true;'''
    replacement = '''            mScreen.putKittyPlacement(placement, row);
            mKittyPlacementGeneration++;
            mKittyPlacementsLive.set(true);
            return true;'''
    if marker not in emulator:
        raise RuntimeError("Cannot mark live placement in TerminalEmulator")
    emulator = emulator.replace(marker, replacement, 1)

    clear_sites = (
        ("if (mAltBuffer.deleteKittyImages(-1, true) > 0) mKittyPlacementGeneration++;",
         "if (mAltBuffer.deleteKittyImages(-1, true) > 0) {\n"
         "                            mKittyPlacementGeneration++;\n"
         "                            mKittyPlacementsLive.set(false);\n"
         "                        }"),
        ("if (!deleted.isEmpty()) mKittyPlacementGeneration++;",
         "if (!deleted.isEmpty()) {\n"
         "            mKittyPlacementGeneration++;\n"
         "            mKittyPlacementsLive.set(false);\n"
         "        }"),
        ("if (mMainBuffer.deleteKittyImages(imageId, true) + mAltBuffer.deleteKittyImages(imageId, true) > 0)\n            mKittyPlacementGeneration++;",
         "if (mMainBuffer.deleteKittyImages(imageId, true) + mAltBuffer.deleteKittyImages(imageId, true) > 0) {\n"
         "            mKittyPlacementGeneration++;\n"
         "            mKittyPlacementsLive.set(false);\n"
         "        }"),
        ("if (mScreen.deleteKittyImages(-1, false) > 0) mKittyPlacementGeneration++;",
         "if (mScreen.deleteKittyImages(-1, false) > 0) {\n"
         "            mKittyPlacementGeneration++;\n"
         "            mKittyPlacementsLive.set(false);\n"
         "        }"),
        ("if (mMainBuffer.deleteKittyImages(-1, true) + mAltBuffer.deleteKittyImages(-1, true) > 0)\n            mKittyPlacementGeneration++;",
         "if (mMainBuffer.deleteKittyImages(-1, true) + mAltBuffer.deleteKittyImages(-1, true) > 0) {\n"
         "            mKittyPlacementGeneration++;\n"
         "            mKittyPlacementsLive.set(false);\n"
         "        }"),
    )
    for old, new in clear_sites:
        if old not in emulator:
            raise RuntimeError("Cannot clear placement flag in TerminalEmulator: " + old[:48])
        emulator = emulator.replace(old, new, 1)
    emulator_path.write_text(emulator)


def patch_app_compatibility(root: Path) -> None:
    terminal_view = root / "src/com/termux/view/TerminalView.java"
    text = terminal_view.read_text()
    marker = "    public synchronized void requestAutoFill(String[] autoFillHints) {"
    wrappers = '''    public synchronized void requestAutoFillUsername() {
        requestAutoFill(android.os.Build.VERSION.SDK_INT >= 26 ? new String[]{View.AUTOFILL_HINT_USERNAME} : null);
    }

    public synchronized void requestAutoFillPassword() {
        requestAutoFill(android.os.Build.VERSION.SDK_INT >= 26 ? new String[]{View.AUTOFILL_HINT_PASSWORD} : null);
    }

'''
    if marker not in text:
        raise RuntimeError("Cannot restore Termux 0.119 autofill helper methods")
    terminal_view.write_text(text.replace(marker, wrappers + marker, 1))

    session_client = root / "src/com/termux/app/terminal/TermuxTerminalSessionActivityClient.java"
    text = session_client.read_text()
    old = "mActivity.getTerminalView().setTypeface(newTypeface);"
    if old not in text:
        raise RuntimeError("Cannot adapt font selection to the imported terminal view API")
    session_client.write_text(text.replace(old,
        "mActivity.getTerminalView().setTypeface(newTypeface, newTypeface, newTypeface, newTypeface);", 1))

    help_activity = root / "src/com/termux/app/activities/HelpActivity.java"
    text = help_activity.read_text()
    text = text.replace("        settings.setAppCacheEnabled(false);\n", "")
    help_activity.write_text(text)

    dialog = root / "src/com/termux/shared/interact/MessageDialogUtils.java"
    text = dialog.read_text()
    text = text.replace("R.style.Theme_AppCompat_Light_Dialog",
                        "androidx.appcompat.R.style.Theme_AppCompat_Light_Dialog")
    dialog.write_text(text)

    view_utils = root / "src/com/termux/shared/view/ViewUtils.java"
    text = view_utils.read_text()
    old = '''        androidx.window.WindowManager windowManager = new androidx.window.WindowManager(context);
        androidx.window.WindowMetrics windowMetrics;
        if (activitySize)
            windowMetrics = windowManager.getCurrentWindowMetrics();
        else
            windowMetrics = windowManager.getMaximumWindowMetrics();
        return new Point(windowMetrics.getBounds().width(), windowMetrics.getBounds().height());'''
    new = '''        android.app.Activity activity = (android.app.Activity) context;
        android.view.WindowManager windowManager = activity.getWindowManager();
        if (android.os.Build.VERSION.SDK_INT >= 30) {
            android.view.WindowMetrics metrics = activitySize
                ? windowManager.getCurrentWindowMetrics()
                : windowManager.getMaximumWindowMetrics();
            return new Point(metrics.getBounds().width(), metrics.getBounds().height());
        }
        android.graphics.Point displaySize = new android.graphics.Point();
        android.view.Display display = windowManager.getDefaultDisplay();
        if (activitySize) display.getSize(displaySize);
        else display.getRealSize(displaySize);
        return displaySize;'''
    if old not in text:
        raise RuntimeError("Cannot adapt AndroidX WindowMetrics access")
    view_utils.write_text(text.replace(old, new, 1))


def patch_cursor_trail(layout_path: Path, activity_path: Path, source_path: Path) -> None:
    layout = layout_path.read_text()
    original = '''            <com.termux.view.TerminalView
                android:id="@+id/terminal_view"
                android:layout_width="match_parent"
                android:layout_height="match_parent"
                android:defaultFocusHighlightEnabled="false"
                android:focusableInTouchMode="true"
                android:scrollbarThumbVertical="@drawable/terminal_scroll_shape"
                android:scrollbars="vertical"
                tools:ignore="UnusedAttribute" />'''
    wrapped = '''            <FrameLayout
                android:id="@+id/terminal_pane_host"
                android:layout_width="match_parent"
                android:layout_height="match_parent">
                <com.termux.view.TerminalView
                    android:id="@+id/terminal_view"
                    android:layout_width="match_parent"
                    android:layout_height="match_parent"
                    android:defaultFocusHighlightEnabled="false"
                    android:focusableInTouchMode="true"
                    android:scrollbarThumbVertical="@drawable/terminal_scroll_shape"
                    android:scrollbars="vertical"
                    tools:ignore="UnusedAttribute" />
            </FrameLayout>'''
    wrapped = wrapped + '''
            <com.termux.app.terminal.CursorTrailOverlayView
                android:id="@+id/cursor_trail_overlay"
                android:layout_width="match_parent"
                android:layout_height="match_parent"
                android:clickable="false"
                android:focusable="false" />'''
    if original not in layout:
        raise RuntimeError(f"Cannot install cursor trail overlay in {layout_path}")
    layout_path.write_text(layout.replace(original, wrapped, 1))

    activity = activity_path.read_text()
    marker = "        mTerminalView = findViewById(R.id.terminal_view);"
    replacement = marker + '''
        mCursorTrailOverlay = findViewById(R.id.cursor_trail_overlay);
        mCursorTrailOverlay.attach(mTerminalView);'''
    if marker not in activity:
        raise RuntimeError(f"Cannot connect cursor trail overlay in {activity_path}")
    activity_path.write_text(activity.replace(marker, replacement, 1))

    source_path.parent.mkdir(parents=True, exist_ok=True)
    source_path.write_text('''package com.termux.app.terminal;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Path;
import android.os.SystemClock;
import android.util.AttributeSet;
import android.view.Choreographer;
import android.view.View;

import androidx.annotation.NonNull;

import com.termux.view.KittyCursorTrail;
import com.termux.view.TerminalView;

/** Lightweight Kitty-style cursor smear drawn above the single Termux terminal view. */
public final class CursorTrailOverlayView extends View implements TerminalView.CursorTrailListener {
    private static final KittyCursorTrail.Config CONFIG = new KittyCursorTrail.Config(10L, 0.10f, 0.40f, 2, 2, true, 0xFF72D7FF);
    private final KittyCursorTrail trail = new KittyCursorTrail();
    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path path = new Path();
    private final Choreographer.FrameCallback frame = time -> { framePosted = false; invalidate(); };
    private TerminalView terminal;
    private boolean enabled = true;
    private boolean framePosted;

    public CursorTrailOverlayView(Context context) {
        this(context, null);
    }

    public CursorTrailOverlayView(Context context, AttributeSet attrs) {
        super(context, attrs);
        setWillNotDraw(false);
        setLayerType(View.LAYER_TYPE_HARDWARE, null);
        paint.setColor(0xA672D7FF);
        paint.setStyle(Paint.Style.FILL);
        paint.setShadowLayer(5f * getResources().getDisplayMetrics().density, 0f, 0f, 0xA672D7FF);
    }

    public void attach(TerminalView view) {
        terminal = view;
        view.setCursorTrailListener(this);
    }

    @Override public void onCursorMayHaveMoved(@NonNull TerminalView view) { invalidate(); }
    @Override public void onCursorTrailSnap(@NonNull TerminalView view) { trail.requestSnapOnNextUpdate(); invalidate(); }
    @Override public void onCursorTrailEnabledChanged(@NonNull TerminalView view, boolean isEnabled) {
        enabled = isEnabled;
        if (!enabled) trail.reset();
        invalidate();
    }

    @Override protected void onDraw(Canvas canvas) {
        super.onDraw(canvas);
        TerminalView view = terminal;
        if (!enabled || view == null || view.mEmulator == null || view.mRenderer == null || view.getTopRow() != 0) {
            trail.reset();
            return;
        }
        float cellWidth = view.mRenderer.getFontWidth();
        float cellHeight = view.mRenderer.getFontLineSpacing();
        int col = view.mEmulator.getCursorCol();
        int row = view.mEmulator.getCursorRow();
        float left = view.getLeft() + view.getHorizontalContentOffset() + col * cellWidth;
        float top = view.getTop() + view.getRowTopPixels(row);
        long now = SystemClock.uptimeMillis();
        boolean animate = trail.update(now, left, top, left + cellWidth, top + cellHeight,
            view.mEmulator.isCursorEnabled(), view.mEmulator.getCursorPositionChangedAtMillis(),
            false, cellWidth, cellHeight, CONFIG);
        if (trail.needsRender()) {
            path.reset();
            path.moveTo(trail.cornerX(0), trail.cornerY(0));
            for (int i = 1; i < KittyCursorTrail.CORNERS; i++) path.lineTo(trail.cornerX(i), trail.cornerY(i));
            path.close();
            paint.setAlpha(Math.round(166f * trail.opacity()));
            canvas.drawPath(path, paint);
        }
        if (animate && !framePosted) {
            framePosted = true;
            Choreographer.getInstance().postFrameCallback(frame);
        }
    }
}
''')


def patch_terminal_panes(root: Path) -> None:
    shutil.copy2(ROOT / "patches/TerminalPaneController.java",
                 root / "src/com/termux/app/terminal/TerminalPaneController.java")
    shutil.copy2(ROOT / "patches/view_terminal_pane.xml",
                 root / "res/layout/view_terminal_pane.xml")

    activity_path = root / "src/com/termux/app/TermuxActivity.java"
    activity = activity_path.read_text()
    marker = "    TerminalView mTerminalView;"
    replacement = marker + '''
    private com.termux.app.terminal.TerminalPaneController mTerminalPaneController;
    private com.termux.app.terminal.CursorTrailOverlayView mCursorTrailOverlay;
    private final java.util.List<com.termux.shared.termux.shell.command.runner.terminal.TermuxSession> mDrawerSessions = new java.util.ArrayList<>();'''
    if marker not in activity:
        raise RuntimeError("Cannot add pane state to TermuxActivity")
    activity = activity.replace(marker, replacement, 1)

    marker = '''        if (mTermuxTerminalViewClient != null)
            mTermuxTerminalViewClient.onCreate();'''
    controller = '''        mTerminalPaneController = new com.termux.app.terminal.TerminalPaneController(
            new com.termux.app.terminal.TerminalPaneController.Host() {
                @Override public TerminalSession createShell(String cwd) {
                    return mTermuxTerminalSessionActivityClient.createPaneSession(cwd);
                }
                @Override public void configurePaneView(TerminalView view) {
                    view.setTerminalViewClient(mTermuxTerminalViewClient);
                    mTermuxTerminalViewClient.configureTerminalPaneFocusListener(view);
                    mTermuxTerminalSessionActivityClient.configureTerminalView(view);
                    view.setKeepScreenOn(mTerminalView.getKeepScreenOn());
                    registerForContextMenu(view);
                }
                @Override public void removeShell(TerminalSession session) {
                    mTermuxTerminalSessionActivityClient.closePaneSession(session);
                }
                @Override public void onActivePaneChanged() {
                    TerminalView active = mTerminalPaneController.getActivePaneView();
                    if (active == null) return;
                    mTerminalView = active;
                    if (mTermuxTerminalExtraKeys != null)
                        mTermuxTerminalExtraKeys.setTerminalView(active);
                    if (mCursorTrailOverlay != null) {
                        if (mTerminalPaneController.getVisiblePaneViews().size() == 1) {
                            mCursorTrailOverlay.setVisibility(View.VISIBLE);
                            mCursorTrailOverlay.attach(active);
                        } else {
                            mCursorTrailOverlay.attach(null);
                            mCursorTrailOverlay.setVisibility(View.GONE);
                        }
                    }
                    mTermuxTerminalSessionActivityClient.updateBackgroundColor();
                }
                @Override public void onTreesChanged() { termuxSessionListNotifyUpdated(); }
                @Override public String defaultCwd() { return mProperties.getDefaultWorkingDirectory(); }
            },
            (android.widget.FrameLayout) findViewById(R.id.terminal_pane_host), getLayoutInflater(), mTerminalView);

'''
    if marker not in activity:
        raise RuntimeError("Cannot initialize terminal pane controller")
    activity = activity.replace(marker, controller + marker, 1)

    activity = activity.replace(
        "mTermuxSessionListViewController = new TermuxSessionsListViewController(this, mTermuxService.getTermuxSessions());",
        "mTermuxSessionListViewController = new TermuxSessionsListViewController(this, mDrawerSessions);\n        termuxSessionListNotifyUpdated();", 1)
    old = '''    public void termuxSessionListNotifyUpdated() {
        mTermuxSessionListViewController.notifyDataSetChanged();
    }'''
    new = '''    public void termuxSessionListNotifyUpdated() {
        if (mTermuxService != null) {
            if (mTermuxTerminalSessionActivityClient != null)
                mTermuxTerminalSessionActivityClient.pruneClosedPaneSessions();
            mDrawerSessions.clear();
            for (com.termux.shared.termux.shell.command.runner.terminal.TermuxSession session : mTermuxService.getTermuxSessions()) {
                TerminalSession terminalSession = session.getTerminalSession();
                boolean hiddenPane = mTerminalPaneController != null && mTerminalPaneController.isSecondaryPane(terminalSession);
                boolean closingPane = mTermuxTerminalSessionActivityClient != null &&
                    mTermuxTerminalSessionActivityClient.isClosingPaneSession(terminalSession);
                if (!hiddenPane && !closingPane) mDrawerSessions.add(session);
            }
        }
        if (mTermuxSessionListViewController != null) mTermuxSessionListViewController.notifyDataSetChanged();
    }'''
    if old not in activity:
        raise RuntimeError("Cannot filter pane shells from the sessions drawer")
    activity = activity.replace(old, new, 1)

    old = '''    public TerminalView getTerminalView() {
        return mTerminalView;
    }'''
    new = '''    public TerminalView getTerminalView() {
        if (mTerminalPaneController != null && mTerminalPaneController.getActivePaneView() != null)
            return mTerminalPaneController.getActivePaneView();
        return mTerminalView;
    }

    public com.termux.app.terminal.TerminalPaneController getTerminalPaneController() {
        return mTerminalPaneController;
    }

    public java.util.List<TerminalView> getTerminalViews() {
        if (mTerminalPaneController != null && !mTerminalPaneController.getAllPaneViews().isEmpty())
            return mTerminalPaneController.getAllPaneViews();
        java.util.List<TerminalView> views = new java.util.ArrayList<>();
        if (mTerminalView != null) views.add(mTerminalView);
        return views;
    }

    public java.util.List<com.termux.shared.termux.shell.command.runner.terminal.TermuxSession> getDrawerSessions() {
        return mDrawerSessions;
    }'''
    if old not in activity:
        raise RuntimeError("Cannot expose the active terminal pane")
    activity = activity.replace(old, new, 1)
    activity = activity.replace("if (mTerminalView != null)\n            return mTerminalView.getCurrentSession();",
                                "if (getTerminalView() != null)\n            return getTerminalView().getCurrentSession();", 1)
    activity_path.write_text(activity)

    extras_path = root / "src/com/termux/shared/termux/terminal/io/TerminalExtraKeys.java"
    extras = extras_path.read_text()
    extras = extras.replace("private final TerminalView mTerminalView;", "private TerminalView mTerminalView;", 1)
    marker = "    @Override\n    public void onExtraKeyButtonClick"
    setter = '''    public void setTerminalView(@NonNull TerminalView terminalView) {
        mTerminalView = terminalView;
    }

'''
    if marker not in extras:
        raise RuntimeError("Cannot make extra keys follow pane focus")
    extras_path.write_text(extras.replace(marker, setter + marker, 1))

    session_path = root / "src/com/termux/app/terminal/TermuxTerminalSessionActivityClient.java"
    session = session_path.read_text()
    old = '''        if (mActivity.getTerminalView().attachSession(session)) {
            // notify about switched session if not already displaying the session
            notifyOfSessionChange();
        }'''
    new = '''        com.termux.app.terminal.TerminalPaneController panes = mActivity.getTerminalPaneController();
        TerminalSession current = mActivity.getCurrentSession();
        if (panes != null) {
            if (panes.getActiveTab() != session) panes.showTab(session);
            else if (panes.getActiveSession() != session) panes.focusSession(session);
            if (current != mActivity.getCurrentSession()) notifyOfSessionChange();
        } else if (mActivity.getTerminalView().attachSession(session)) {
            notifyOfSessionChange();
        }'''
    if old not in session:
        raise RuntimeError("Cannot route selected sessions through the pane controller")
    session = session.replace(old, new, 1)

    old = '''    public void switchToSession(boolean forward) {
        TermuxService service = mActivity.getTermuxService();
        if (service == null) return;

        TerminalSession currentTerminalSession = mActivity.getCurrentSession();
        int index = service.getIndexOfSession(currentTerminalSession);
        int size = service.getTermuxSessionsSize();
        if (forward) {
            if (++index >= size) index = 0;
        } else {
            if (--index < 0) index = size - 1;
        }

        TermuxSession termuxSession = service.getTermuxSession(index);
        if (termuxSession != null)
            setCurrentSession(termuxSession.getTerminalSession());
    }

    public void switchToSession(int index) {
        TermuxService service = mActivity.getTermuxService();
        if (service == null) return;

        TermuxSession termuxSession = service.getTermuxSession(index);
        if (termuxSession != null)
            setCurrentSession(termuxSession.getTerminalSession());
    }'''
    new = '''    public void switchToSession(boolean forward) {
        java.util.List<TermuxSession> sessions = mActivity.getDrawerSessions();
        if (sessions.isEmpty()) return;
        com.termux.app.terminal.TerminalPaneController panes = mActivity.getTerminalPaneController();
        TerminalSession currentTab = panes == null ? mActivity.getCurrentSession() : panes.getActiveTab();
        int index = -1;
        for (int i = 0; i < sessions.size(); i++) {
            if (sessions.get(i).getTerminalSession() == currentTab) { index = i; break; }
        }
        if (index < 0) index = forward ? -1 : 0;
        index = forward ? (index + 1) % sessions.size() : (index - 1 + sessions.size()) % sessions.size();
        setCurrentSession(sessions.get(index).getTerminalSession());
    }

    public void switchToSession(int index) {
        java.util.List<TermuxSession> sessions = mActivity.getDrawerSessions();
        if (index >= 0 && index < sessions.size()) setCurrentSession(sessions.get(index).getTerminalSession());
    }

    @Nullable public TerminalSession createPaneSession(String cwd) {
        TermuxService service = mActivity.getTermuxService();
        if (service == null) return null;
        if (service.getTermuxSessionsSize() >= MAX_SESSIONS) {
            new AlertDialog.Builder(mActivity).setTitle(R.string.title_max_terminals_reached)
                .setMessage(R.string.msg_max_terminals_reached).setPositiveButton(android.R.string.ok, null).show();
            return null;
        }
        TermuxSession created = service.createTermuxSession(null, null, null, cwd,
            false, null);
        return created == null ? null : created.getTerminalSession();
    }

    public void closeActivePane() {
        com.termux.app.terminal.TerminalPaneController panes = mActivity.getTerminalPaneController();
        if (panes == null) return;
        TerminalSession closing = panes.closeActivePane();
        if (closing != null) closePaneSession(closing);
    }

    public void splitPane(int orientation) {
        com.termux.app.terminal.TerminalPaneController panes = mActivity.getTerminalPaneController();
        if (panes != null) panes.split(orientation);
    }

    public void closePaneSession(TerminalSession session) {
        if (session == null) return;
        boolean firstCloseRequest = mClosingPaneSessions.add(session);
        TermuxService service = mActivity.getTermuxService();
        if (firstCloseRequest && service != null && service.getIndexOfSession(session) >= 0)
            service.removeTermuxSession(session);
        termuxSessionListNotifyUpdated();
    }

    public boolean isClosingPaneSession(TerminalSession session) {
        return mClosingPaneSessions.contains(session);
    }'''
    if old not in session:
        raise RuntimeError("Cannot update session navigation for pane tabs")
    session = session.replace(old, new, 1)

    marker = "    public boolean isClosingPaneSession(TerminalSession session) {\n        return mClosingPaneSessions.contains(session);\n    }"
    prune = marker + '''

    public void pruneClosedPaneSessions() {
        TermuxService service = mActivity.getTermuxService();
        if (service == null) return;
        java.util.Iterator<TerminalSession> iterator = mClosingPaneSessions.iterator();
        while (iterator.hasNext()) {
            if (service.getIndexOfSession(iterator.next()) < 0) iterator.remove();
        }
    }'''
    if marker not in session:
        raise RuntimeError("Cannot prune closed pane sessions")
    session = session.replace(marker, prune, 1)

    old = '''        if (mActivity.getCurrentSession() == changedSession) mActivity.getTerminalView().onScreenUpdated();'''
    new = '''        com.termux.app.terminal.TerminalPaneController panes = mActivity.getTerminalPaneController();
        com.termux.view.TerminalView paneView = panes == null ? null : panes.getViewForSession(changedSession);
        if (paneView != null) paneView.onScreenUpdated();
        else if (mActivity.getCurrentSession() == changedSession) mActivity.getTerminalView().onScreenUpdated();'''
    if old not in session:
        raise RuntimeError("Cannot refresh output in the matching pane")
    session = session.replace(old, new, 1)

    marker = "    private SoundPool mBellSoundPool;"
    if marker not in session:
        raise RuntimeError("Cannot add pane-close tracking")
    session = session.replace(marker, marker + "\n\n    private final java.util.Set<TerminalSession> mClosingPaneSessions = new java.util.HashSet<>();", 1)

    old = '''        int index = service.getIndexOfSession(finishedSession);

        // For plugin commands that expect the result back, we should immediately close the session'''
    new = '''        com.termux.app.terminal.TerminalPaneController panes = mActivity.getTerminalPaneController();
        if ((panes != null && panes.onSessionFinished(finishedSession)) || mClosingPaneSessions.contains(finishedSession)) {
            closePaneSession(finishedSession);
            return;
        }

        int index = service.getIndexOfSession(finishedSession);

        // For plugin commands that expect the result back, we should immediately close the session'''
    if old not in session:
        raise RuntimeError("Cannot route pane shell exits")
    session = session.replace(old, new, 1)

    old = '''        int index = service.removeTermuxSession(finishedSession);

        int size = service.getTermuxSessionsSize();
        if (size == 0) {
            // There are no sessions to show, so finish the activity.
            mActivity.finishActivityIfNotFinishing();
        } else {
            if (index >= size) {
                index = size - 1;
            }
            TermuxSession termuxSession = service.getTermuxSession(index);
            if (termuxSession != null)
                setCurrentSession(termuxSession.getTerminalSession());
        }'''
    new = '''        int index = service.getIndexOfSession(finishedSession);
        com.termux.app.terminal.TerminalPaneController panes = mActivity.getTerminalPaneController();
        if (panes != null) panes.removeTab(finishedSession);
        service.removeTermuxSession(finishedSession);
        termuxSessionListNotifyUpdated();

        java.util.List<TermuxSession> sessions = mActivity.getDrawerSessions();
        TermuxSession next = null;
        int start = sessions.isEmpty() ? 0 : Math.min(Math.max(index, 0), sessions.size() - 1);
        for (int offset = 0; offset < sessions.size(); offset++) {
            int candidate = (start + offset) % sessions.size();
            TermuxSession item = sessions.get(candidate);
            if (item.getTerminalSession() != finishedSession) { next = item; break; }
        }
        if (next == null) {
            TermuxSession last = service.getLastTermuxSession();
            if (last != null && last.getTerminalSession() != finishedSession) next = last;
        }
        if (next == null) mActivity.finishActivityIfNotFinishing();
        else setCurrentSession(next.getTerminalSession());'''
    if old not in session:
        raise RuntimeError("Cannot keep session removal on visible tabs")
    session = session.replace(old, new, 1)

    old = '''        final int indexOfSession = service.getIndexOfSession(session);
        if (indexOfSession < 0) return;'''
    new = '''        TerminalSession selectedTab = session;
        com.termux.app.terminal.TerminalPaneController panes = mActivity.getTerminalPaneController();
        if (panes != null && panes.getActiveTab() != null) selectedTab = panes.getActiveTab();
        int indexOfSession = -1;
        java.util.List<TermuxSession> visibleSessions = mActivity.getDrawerSessions();
        for (int i = 0; i < visibleSessions.size(); i++) {
            if (visibleSessions.get(i).getTerminalSession() == selectedTab) { indexOfSession = i; break; }
        }
        if (indexOfSession < 0) return;
        final int selectedIndex = indexOfSession;'''
    if old not in session:
        raise RuntimeError("Cannot scroll to the selected pane tab")
    session = session.replace(old, new, 1)
    session = session.replace("termuxSessionsListView.setItemChecked(indexOfSession, true);",
                              "termuxSessionsListView.setItemChecked(selectedIndex, true);", 1)
    session = session.replace("smoothScrollToPosition(indexOfSession)",
                              "smoothScrollToPosition(selectedIndex)", 1)

    marker = "    public void checkForFontAndColors() {"
    pane_focus_listener = '''    private final View.OnFocusChangeListener mTerminalPaneFocusChangeListener = new View.OnFocusChangeListener() {
        @Override public void onFocusChange(View view, boolean hasFocus) {
            EditText textInputView = mActivity.findViewById(R.id.terminal_toolbar_text_input);
            if (hasFocus || (textInputView != null && textInputView.hasFocus())) {
                if (mShowSoftKeyboardIgnoreOnce) {
                    mShowSoftKeyboardIgnoreOnce = false;
                    return;
                }
                Logger.logVerbose(LOG_TAG, "Showing soft keyboard on focus change");
                KeyboardUtils.setSoftKeyboardVisibility(getShowSoftKeyboardRunnable(), mActivity,
                    mActivity.getTerminalView(), true);
                return;
            }

            // TerminalView focus moves directly between split panes. Wait until Android finishes
            // that transfer before hiding the IME, then hide only if no terminal/editor took focus.
            new android.os.Handler(android.os.Looper.getMainLooper()).post(() -> {
                for (TerminalView paneView : mActivity.getTerminalViews())
                    if (paneView.hasFocus()) return;
                EditText currentTextInput = mActivity.findViewById(R.id.terminal_toolbar_text_input);
                if (currentTextInput != null && currentTextInput.hasFocus()) return;
                Logger.logVerbose(LOG_TAG, "Hiding soft keyboard after terminal focus left");
                KeyboardUtils.setSoftKeyboardVisibility(getShowSoftKeyboardRunnable(), mActivity,
                    mActivity.getTerminalView(), false);
            });
        }
    };

'''
    configure = '''    public void configureTerminalView(com.termux.view.TerminalView view) {
        try {
            File fontFile = TermuxConstants.TERMUX_FONT_FILE;
            Typeface typeface = (fontFile.exists() && fontFile.length() > 0)
                ? Typeface.createFromFile(fontFile) : Typeface.MONOSPACE;
            int textSize = mActivity.getPreferences().getFontSize();
            String configuredSize = mActivity.getProperties().getPropertyValue("terminal-font-size", null, true);
            if (configuredSize != null) {
                int size = Integer.parseInt(configuredSize.trim());
                if (size >= 4 && size <= 72) textSize = size;
            }
            // A freshly inflated TerminalView has no renderer until its first text size is set.
            // setTypeface() rebuilds the renderer and dereferences the previous one, so size it
            // first. This also applies the configured size in one renderer construction.
            view.setTextSize(textSize);
            view.setTypeface(typeface, typeface, typeface, typeface);
        } catch (Exception e) {
            Logger.logStackTraceWithMessage(LOG_TAG, "Error configuring terminal pane", e);
        }
    }

'''
    if marker not in session:
        raise RuntimeError("Cannot configure pane fonts")
    session = session.replace(marker, configure + marker, 1)
    old = '''            final Typeface newTypeface = (fontFile.exists() && fontFile.length() > 0) ? Typeface.createFromFile(fontFile) : Typeface.MONOSPACE;
            mActivity.getTerminalView().setTypeface(newTypeface, newTypeface, newTypeface, newTypeface);'''
    new = '''            for (com.termux.view.TerminalView view : mActivity.getTerminalViews())
                configureTerminalView(view);'''
    if old not in session:
        raise RuntimeError("Cannot apply font changes to every pane")
    session = session.replace(old, new, 1)

    session_path.write_text(session)

    terminal_client_path = root / "src/com/termux/app/terminal/TermuxTerminalViewClient.java"
    terminal_client = terminal_client_path.read_text()
    focus_listener_field_marker = "    private boolean mShowSoftKeyboardWithDelayOnce;"
    if focus_listener_field_marker not in terminal_client:
        raise RuntimeError("Cannot add shared terminal-pane keyboard focus handling")
    focus_listener_field = pane_focus_listener.replace(
        "for (TerminalView paneView", "for (com.termux.view.TerminalView paneView")
    focus_listener_field += '''    public void configureTerminalPaneFocusListener(com.termux.view.TerminalView view) {
        view.setOnFocusChangeListener(mTerminalPaneFocusChangeListener);
    }

'''
    terminal_client = terminal_client.replace(
        focus_listener_field_marker,
        focus_listener_field_marker + "\n\n" + focus_listener_field,
        1)
    focus_listener_marker = "        mActivity.getTerminalView().setOnFocusChangeListener("
    focus_listener_start = terminal_client.find(focus_listener_marker)
    focus_listener_end = terminal_client.find("        // Do not force show soft keyboard", focus_listener_start)
    if focus_listener_start < 0 or focus_listener_end < 0:
        raise RuntimeError("Cannot install pane-aware soft keyboard focus handling")
    focus_listener_setup = '''        for (com.termux.view.TerminalView paneView : mActivity.getTerminalViews())
            paneView.setOnFocusChangeListener(mTerminalPaneFocusChangeListener);

'''
    terminal_client = terminal_client[:focus_listener_start] + focus_listener_setup + terminal_client[focus_listener_end:]
    terminal_client_path.write_text(terminal_client)

    overlay_path = root / "src/com/termux/app/terminal/CursorTrailOverlayView.java"
    overlay = overlay_path.read_text()
    overlay = overlay.replace("import androidx.annotation.NonNull;", "import androidx.annotation.NonNull;\nimport androidx.annotation.Nullable;", 1)
    old = '''    public void attach(TerminalView view) {
        terminal = view;
        view.setCursorTrailListener(this);
    }'''
    new = '''    public void attach(@Nullable TerminalView view) {
        if (terminal != null) terminal.setCursorTrailListener(null);
        terminal = view;
        trail.reset();
        if (view != null) view.setCursorTrailListener(this);
        invalidate();
    }'''
    if old not in overlay:
        raise RuntimeError("Cannot retarget cursor overlay when focus changes")
    overlay_path.write_text(overlay.replace(old, new, 1))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--native", action="store_true", help="descargar bootstrap y compilar .so con NDK")
    parser.add_argument("--native-only", action="store_true",
                        help="compilar y copiar .so sin limpiar el proyecto ya preparado")
    args = parser.parse_args()
    pins = read_pins()
    upstream = checkout_upstream("termux-app", pins["TERMUX_REPOSITORY"], pins["TERMUX_COMMIT"])
    terminal_upstream = checkout_upstream("termux-launcher", pins["TERMUX_TERMINAL_REPOSITORY"],
                                          pins["TERMUX_TERMINAL_COMMIT"])
    variant = os.environ.get("TERMUX_PACKAGE_VARIANT", "pacman-android-7")
    bootstrap_lock = json.loads((ROOT / "bootstrap.lock.json").read_text())
    if variant != bootstrap_lock["variant"]:
        raise RuntimeError(f"This port pins {bootstrap_lock['variant']}; got {variant}")
    if args.native_only:
        copy_bootstraps(upstream, bootstrap_lock, find_ndk_build())
        print("Native libraries staged and verified under lib/<abi>/")
        return 0
    version_name, version_code, min_sdk, target_sdk, compile_sdk = source_version(upstream)
    min_sdk = max(min_sdk, 24)
    local_version = f"{version_name}-apkc.{pins['TERMUX_COMMIT'][:8]}"

    clean_stage()
    render_manifest(upstream, min_sdk)
    copy_tree(upstream / "app/src/main/java", ROOT / "src")
    for module, _package in MODULES:
        source_project = terminal_upstream if module in ("terminal-emulator", "terminal-view") else upstream
        copy_tree(source_project / module / "src/main/java", ROOT / "src", overwrite=True)
    run(["git", "apply", "--directory=src", str(ROOT / "patches/sixel-batched-pixels.patch"),
         str(ROOT / "patches/graphics-overhead.patch"),
         str(ROOT / "patches/kitty-transport-optimizations.patch"),
         str(ROOT / "patches/ts-file-secure.patch"),
         str(ROOT / "patches/bitmap-pool.patch")], cwd=ROOT)
    # Secure t=s helper: android.system.Os exposes O_NOFOLLOW on every supported API, so the
    # open/fstat/pread validation lives in Java (no extra native library or NDK module).
    shutil.copy2(ROOT / "patches/java/TsSecureFile.java",
                 ROOT / "src/com/termux/terminal/TsSecureFile.java")
    # Reusable ARGB buffers for t=s frames (one pool per session, four ring slots).
    shutil.copy2(ROOT / "patches/java/KittyFramePool.java",
                 ROOT / "src/com/termux/terminal/KittyFramePool.java")
    # A4: pace onScreenUpdated() on vsync (last pending frame wins) after the t=s
    # secure helper is staged; no Async prototype or research counters here.
    patch_vsync_invalidate(ROOT)
    copy_tree(upstream / "app/src/main/res", ROOT / "res")
    for module, _package in MODULES:
        copy_tree(upstream / module / "src/main/assets", ROOT / "assets")

    patch_app_compatibility(ROOT)

    build_config = ROOT / "src/com/termux/BuildConfig.java"
    build_config.parent.mkdir(parents=True, exist_ok=True)
    build_config.write_text(f'''package com.termux;

public final class BuildConfig {{
    public static final String TERMUX_PACKAGE_VARIANT = "{variant}";
    public static final Integer TERMUX_APP__BOOTSTRAP_MIN_SDK = 24;
    public static final String TERMUX_APP__BOOTSTRAP_MIN_RELEASE = "7.0";
    public static final Integer TERMUX_APP__BOOTSTRAP_MAX_SDK = null;
    public static final String TERMUX_APP__BOOTSTRAP_MAX_RELEASE = null;
    private BuildConfig() {{}}
}}
''')

    patch_pacman_support(ROOT / "src/com/termux/shared/termux/TermuxBootstrap.java")
    patch_terminal_shortcuts(ROOT / "src/com/termux/app/terminal/TermuxTerminalViewClient.java")
    patch_terminal_properties(
        ROOT / "src/com/termux/shared/termux/settings/properties/TermuxPropertyConstants.java",
        ROOT / "src/com/termux/shared/termux/settings/properties/TermuxSharedProperties.java")
    patch_cursor_trail(ROOT / "res/layout/activity_termux.xml",
                       ROOT / "src/com/termux/app/TermuxActivity.java",
                       ROOT / "src/com/termux/app/terminal/CursorTrailOverlayView.java")
    patch_terminal_panes(ROOT)
    # Frame pacing after the panes are wired: the activity and view listeners must exist first.
    patch_frame_pacing(ROOT)
    (ROOT / "THIRD_PARTY_NOTICES-TERMUX-LAUNCHER.md").write_text(
        "# Atribuciones del motor de terminal\n\n"
        "El código de `terminal-emulator` y `terminal-view` se adapta de "
        "[PickleHik3/termux-launcher](https://github.com/PickleHik3/termux-launcher), "
        f"commit `{pins['TERMUX_TERMINAL_COMMIT']}`. El proyecto se distribuye bajo GPL-3.0-only.\n\n"
        "El árbol de paneles se basa en la implementación de paneles de PickleHik3/termux-launcher, "
        "commit `9018c8be69a36ad3b8e7b1cabe5700363eb47a6d`, adaptada al selector de sesiones de Termux.\n\n"
        "El emulador deriva de Terminal Emulator for Android (Apache-2.0). El soporte de Kitty "
        "Graphics y la estela del cursor incluyen adaptaciones de kitty (GPL-3.0-only). "
        "Se conservan Sixel y el código de licencias correspondiente.\n")
    shutil.copy2(terminal_upstream / "LICENSE", ROOT / "LICENSE-GPL-3.0")
    shutil.copy2(terminal_upstream / "LICENSE-TERMINAL-EMULATOR", ROOT / "LICENSE-TERMINAL-EMULATOR")

    for module, package in MODULES:
        module_upstream = terminal_upstream if module in ("terminal-emulator", "terminal-view") else upstream
        local_module_aar(module_upstream, module, package, local_version)

    deps_path = ROOT / "deps.json"
    deps = json.loads(deps_path.read_text())
    for entry in deps["direct"]:
        if entry["coord"].startswith(LOCAL_GROUP + ":"):
            group, artifact, _old_version = entry["coord"].split(":", 2)
            entry["coord"] = f"{group}:{artifact}:{local_version}"
    deps_path.write_text(json.dumps(deps, indent=2, ensure_ascii=False) + "\n")

    print(f"Prepared Termux {version_name} ({version_code}), compile SDK {compile_sdk}, "
          f"API {min_sdk}-{target_sdk}, source {pins['TERMUX_COMMIT']}")
    print(f"Internal module AARs staged in ~/.m2 as {LOCAL_GROUP}:*:{local_version}")
    if args.native:
        copy_bootstraps(upstream, bootstrap_lock,
                        find_ndk_build())
        print("Native libraries staged and verified under lib/<abi>/")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError, subprocess.CalledProcessError, KeyError, AttributeError) as exc:
        print(f"prepare: {exc}", file=sys.stderr)
        raise SystemExit(1)
