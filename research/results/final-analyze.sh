#!/usr/bin/env bash
# Analyse one final-measure.sh result dir: traversal B/s, t=s accept/ack frames/s.
# Acks come only from TsSecureFile.debug() behind log.tag.TermuxTsSecure=DEBUG.
set -uo pipefail
dir=${1:?usage: final-analyze.sh RESULT_DIR}
python3 - "$dir" <<'PY'
import re, sys, pathlib
base = pathlib.Path(sys.argv[1])
trace = base / "atrace.txt"
log = base / "logcat.txt"
begins = []
if trace.exists():
    for line in trace.open(errors="ignore"):
        m = re.search(r"([\d.]+):\s+tracing_mark_write: B\|\d+\|traversal", line)
        if m:
            begins.append(float(m.group(1)))

def ts(line):
    m = re.match(r"\d\d-\d\d (\d\d):(\d\d):(\d\d\.\d+)", line)
    if not m:
        return None
    return int(m.group(1))*3600 + int(m.group(2))*60 + float(m.group(3))

accepts, acks, errors = [], [], []
for line in log.open(errors="ignore"):
    t = ts(line)
    if t is None or "TermuxTsSecure" not in line:
        continue
    if "accept seq=" in line:
        accepts.append(t)
    if ("ack ok seq=" in line or "superseded ack seq=" in line
            or "coalesced ack seq=" in line):
        acks.append(t)
    if ("error ack seq=" in line or "ack reject code=" in line
            or "superseded ack reject code=" in line or "coalesced ack reject code=" in line):
        errors.append(t)

def report(label, values):
    if not values:
        print(f"{label}: 0 events")
        return
    span = values[-1] - values[0]
    print(f"{label}: events={len(values)} span_s={span:.3f} avg_fps={len(values)/span:.1f}")
    t0 = values[0]
    print("  per second:", [sum(1 for t in values if s <= t-t0 < s+1)
                             for s in range(int(span)+1)])

print(f"dir: {base}")
report("traversal(B)", begins)
report("t=s accept", accepts)
report("t=s ack ok", acks)
print(f"t=s error acks: {len(errors)}")
PY
