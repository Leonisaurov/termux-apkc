#!/usr/bin/env python3
"""Merge duplicate declare-styleables for apkc's flattened resource link."""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: patch_apkc_deps.py PATH_TO_APKC_DEPS")

path = Path(sys.argv[1])
source = path.read_text()

replacements = [
    (
        '''        self.files = {}
        self.entries = []
''',
        '''        self.files = {}
        self.entries = []
        self.styleables = {}
'''
    ),
    (
        '''                    if (stype, ident, folder) in reserved:
                        drop.add(id(child))
                        dropped_names.append(f"{stype}/{ident}")
                        continue
                    reserved.add((stype, ident, folder))
                    symbols.add((stype, ident))
''',
        '''                    if (stype, ident, folder) in reserved:
                        if stype == "styleable":
                            # AARs may extend the same styleable. Merge unique attrs
                            # into the first declaration instead of emitting a second
                            # conflicting resource or dropping required attrs.
                            previous = plan.styleables.get((ident, folder))
                            if previous:
                                previous_data, previous_origin, previous_kind = plan.files[previous]
                                previous_root = ET.fromstring(previous_data)
                                previous_styleable = next(
                                    (item for item in previous_root
                                     if _local(item.tag) == "declare-styleable"
                                     and item.get("name") == ident),
                                    None,
                                )
                                if previous_styleable is not None:
                                    seen = {
                                        item.get("name") for item in previous_styleable
                                        if _local(item.tag) == "attr"
                                    }
                                    for item in child:
                                        name = item.get("name")
                                        if _local(item.tag) == "attr" and name and name not in seen:
                                            previous_styleable.append(_clone(item))
                                            seen.add(name)
                                    ET.indent(previous_root)
                                    merged = (
                                        '<?xml version="1.0" encoding="utf-8"?>\\n'
                                        + ET.tostring(previous_root, encoding="unicode")
                                    ).encode()
                                    plan.files[previous] = (merged, previous_origin, previous_kind)
                                    for entry in plan.entries:
                                        if entry["path"] == previous:
                                            entry["sha1"] = sha1hex(merged)
                                            break
                            drop.add(id(child))
                            dropped_names.append(f"{stype}/{ident}")
                            continue
                        drop.add(id(child))
                        dropped_names.append(f"{stype}/{ident}")
                        continue
                    reserved.add((stype, ident, folder))
                    symbols.add((stype, ident))
                    if stype == "styleable":
                        plan.styleables[(ident, folder)] = target
'''
    ),
]

for before, after in replacements:
    if before not in source:
        raise SystemExit("expected apkc-deps resource merge block was not found")
    source = source.replace(before, after, 1)

path.write_text(source)
