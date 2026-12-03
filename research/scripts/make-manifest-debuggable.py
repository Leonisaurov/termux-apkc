#!/usr/bin/env python3
"""Make the staged Termux manifest debuggable (research builds only)."""
import sys
import xml.etree.ElementTree as ET

ANDROID = "http://schemas.android.com/apk/res/android"
ET.register_namespace("android", ANDROID)

path = sys.argv[1]
tree = ET.parse(path)
root = tree.getroot()
app = root.find("application")
if app is None:
    raise SystemExit("no <application> element")
app.set(f"{{{ANDROID}}}debuggable", "true")
tree.write(path, encoding="utf-8", xml_declaration=True)
print("debuggable=true set in", path)
