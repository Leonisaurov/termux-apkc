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
UPSTREAM_URL = "https://github.com/termux/termux-app.git"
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


def checkout_upstream(commit: str) -> Path:
    work = ROOT / ".termux-apkc"
    checkout = work / "termux-app"
    work.mkdir(parents=True, exist_ok=True)
    if not (checkout / ".git").exists():
        run(["git", "clone", "--filter=blob:none", UPSTREAM_URL, str(checkout)])
    have = subprocess.run(["git", "-C", str(checkout), "cat-file", "-e", f"{commit}^{{commit}}"],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
    if not have:
        run(["git", "-C", str(checkout), "fetch", "--depth", "1", "origin", commit])
    run(["git", "-C", str(checkout), "checkout", "--detach", commit])
    actual = run(["git", "-C", str(checkout), "rev-parse", "HEAD"])
    if actual != commit:
        raise RuntimeError(f"Termux checkout {actual} does not match pinned commit {commit}")
    return checkout


def copy_tree(source: Path, destination: Path) -> None:
    if not source.exists():
        return
    for src in source.rglob("*"):
        if not src.is_file():
            continue
        dst = destination / src.relative_to(source)
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.exists() and dst.read_bytes() != src.read_bytes():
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


def render_manifest(upstream: Path) -> None:
    source = upstream / "app/src/main/AndroidManifest.xml"
    tree = ET.parse(source)
    root = tree.getroot()
    root.set("package", "com.termux")
    version_name, version_code, min_sdk, target_sdk, _ = source_version(upstream)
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
    encoded_version = urllib.parse.quote(version, safe="-._")
    for arch, expected in lock["files"].items():
        target = cpp_dir / f"bootstrap-{arch}.zip"
        if not target.exists() or hashlib.sha256(target.read_bytes()).hexdigest() != expected:
            url = ("https://github.com/termux/termux-packages/releases/download/"
                   f"bootstrap-{encoded_version}/bootstrap-{arch}.zip")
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


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--native", action="store_true", help="descargar bootstrap y compilar .so con NDK")
    parser.add_argument("--native-only", action="store_true",
                        help="compilar y copiar .so sin limpiar el proyecto ya preparado")
    args = parser.parse_args()
    pins = read_pins()
    upstream = checkout_upstream(pins["TERMUX_COMMIT"])
    if args.native_only:
        variant = os.environ.get("TERMUX_PACKAGE_VARIANT", "apt-android-7")
        bootstrap_lock = json.loads((ROOT / "bootstrap.lock.json").read_text())
        if variant != bootstrap_lock["variant"]:
            raise RuntimeError(f"This port pins {bootstrap_lock['variant']}; got {variant}")
        copy_bootstraps(upstream, bootstrap_lock, find_ndk_build())
        print("Native libraries staged and verified under lib/<abi>/")
        return 0
    version_name, version_code, min_sdk, target_sdk, compile_sdk = source_version(upstream)
    local_version = f"{version_name}-apkc.{pins['TERMUX_COMMIT'][:8]}"

    clean_stage()
    render_manifest(upstream)
    copy_tree(upstream / "app/src/main/java", ROOT / "src")
    for module, _package in MODULES:
        copy_tree(upstream / module / "src/main/java", ROOT / "src")
    copy_tree(upstream / "app/src/main/res", ROOT / "res")
    for module, _package in MODULES:
        copy_tree(upstream / module / "src/main/assets", ROOT / "assets")

    build_config = ROOT / "src/com/termux/BuildConfig.java"
    build_config.parent.mkdir(parents=True, exist_ok=True)
    build_config.write_text('''package com.termux;

public final class BuildConfig {
    public static final String TERMUX_PACKAGE_VARIANT = "apt-android-7";
    private BuildConfig() {}
}
''')

    for module, package in MODULES:
        local_module_aar(upstream, module, package, local_version)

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
        variant = os.environ.get("TERMUX_PACKAGE_VARIANT", "apt-android-7")
        bootstrap_lock = json.loads((ROOT / "bootstrap.lock.json").read_text())
        if variant != bootstrap_lock["variant"]:
            raise RuntimeError(f"This port pins {bootstrap_lock['variant']}; got {variant}")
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
