#!/usr/bin/env python3
"""Ensure AndroidX Startup metadata and native-library extraction are explicit."""
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

ANDROID = "http://schemas.android.com/apk/res/android"
ET.register_namespace("android", ANDROID)


def android(name):
    return f"{{{ANDROID}}}{name}"


def main():
    if len(sys.argv) != 2:
        raise SystemExit("usage: ensure_startup_metadata.py AndroidManifest.xml")
    manifest = Path(sys.argv[1])
    tree = ET.parse(manifest)
    root = tree.getroot()
    app = next((node for node in root if node.tag.rsplit("}", 1)[-1] == "application"), None)
    if app is None:
        raise SystemExit("AndroidManifest.xml has no <application>")

    # apkc compresses native libraries unless the manifest explicitly requests
    # extraction. Android must extract them so System.loadLibrary can find them.
    app.set(android("extractNativeLibs"), "true")

    provider_name = "androidx.startup.InitializationProvider"
    initializer_name = "androidx.lifecycle.ProcessLifecycleInitializer"
    provider = next(
        (node for node in app
         if node.tag.rsplit("}", 1)[-1] == "provider"
         and node.get(android("name")) == provider_name),
        None,
    )
    if provider is None:
        provider = ET.SubElement(app, "provider", {
            android("name"): provider_name,
            android("authorities"): "com.termux.androidx-startup",
            android("exported"): "false",
        })

    exists = any(
        node.tag.rsplit("}", 1)[-1] == "meta-data"
        and node.get(android("name")) == initializer_name
        for node in provider
    )
    if not exists:
        ET.SubElement(provider, "meta-data", {
            android("name"): initializer_name,
            android("value"): "androidx.startup",
        })

    ET.indent(tree, space="    ")
    tree.write(manifest, encoding="utf-8", xml_declaration=True)


if __name__ == "__main__":
    main()
