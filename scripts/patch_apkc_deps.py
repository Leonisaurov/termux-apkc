#!/usr/bin/env python3
"""Keep duplicate declare-styleable resource declarations for apkc's flattened link."""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: patch_apkc_deps.py PATH_TO_APKC_DEPS")

path = Path(sys.argv[1])
source = path.read_text()
before = '''                    if (stype, ident, folder) in reserved:
                        drop.add(id(child))
'''
after = '''                    if (stype, ident, folder) in reserved:
                        # Multiple AARs can extend the same declare-styleable. Dropping
                        # the whole node also drops its implicit attr declarations, which
                        # makes aapt2 fail when flattened resources are linked in the app.
                        # Keep the declaration so aapt2 can merge the styleable's attrs.
                        if stype == "styleable":
                            continue
                        drop.add(id(child))
'''
if before not in source:
    raise SystemExit("expected apkc-deps resource merge block was not found")
path.write_text(source.replace(before, after, 1))
