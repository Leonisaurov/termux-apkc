#!/data/data/com.termux/files/usr/bin/bash
# Adversarial t=s receiver checks. Run from a Termux session; results in
# /sdcard/Download/ts-adversarial.log and logcat tag TermuxTsSecure.
set -u
export PATH="$PREFIX/bin:$PATH"
LOG=/sdcard/Download/ts-adversarial.log
: > "$LOG"
log() { printf '%s\n' "$*" >> "$LOG"; }

send() {
    local p="$1" w="${2:-16}" h="${3:-16}" enc
    enc=$(printf '%s' "$p" | base64 | tr -d '\n')
    printf '\033_Ga=T,t=s,f=24,s=%s,v=%s,C=1,q=2,m=0;%s\033\\' "$w" "$h" "$enc"
}

D="$TMPDIR"
log "tmp=$D"

# 1. Final component is a symlink: O_NOFOLLOW must reject before any read.
ln -sf "$D/kitty-frame.target.0" "$D/kitty-frame.link.0"
log "case1 symlink"
send "$D/kitty-frame.link.0"

# 2. FIFO: must be rejected by fstat(S_ISREG) without blocking on a read.
rm -f "$D/kitty-frame.fifo.0"
mkfifo "$D/kitty-frame.fifo.0"
log "case2 fifo"
send "$D/kitty-frame.fifo.0"

# 3. Truncated regular file: st_size mismatch, no mmap, so no SIGBUS.
printf 'abc' > "$D/kitty-frame.trunc.0"
chmod 600 "$D/kitty-frame.trunc.0"
log "case3 truncated"
send "$D/kitty-frame.trunc.0"

# 4. Huge geometry: pixel bytes exceed the 16 MiB ceiling before opening anything.
log "case4 huge"
send "$D/kitty-frame.nope.0" 3000 3000

# 5. Descriptor outside TMPDIR: canonical-path guard.
log "case5 device"
send "/dev/zero"

# 6. Sibling ack is a symlink: writeAck must not follow it.
dd if=/dev/zero of="$D/kitty-frame.acklink.0" bs=776 count=1 status=none
chmod 600 "$D/kitty-frame.acklink.0"
ln -sf /dev/null "$D/kitty-frame.acklink.0.ack"
log "case6 ack-symlink"
send "$D/kitty-frame.acklink.0"

# 7. Valid frame with a real 8-byte ack: reader must still work after all rejects.
dd if=/dev/zero of="$D/kitty-frame.ok.0" bs=776 count=1 status=none
chmod 600 "$D/kitty-frame.ok.0"
: > "$D/kitty-frame.ok.0.ack"
chmod 600 "$D/kitty-frame.ok.0.ack"
truncate -s 8 "$D/kitty-frame.ok.0.ack"
log "case7 valid"
send "$D/kitty-frame.ok.0"

# 8. Producer disconnects mid-ring: terminal must stay alive.
cp /sdcard/Download/kitty_pump "$D/kitty_pump"
chmod 755 "$D/kitty_pump"
export KITTY_SHM_PATH="$D/kitty-frame.bin"
export KITTY_SHM_RING=2
# stdout carries the APCs and must reach the terminal; only stderr goes to the log.
"$D/kitty_pump" 1280 720 60 0 0 4096 2>>"$LOG" &
pid=$!
sleep 1
kill -9 "$pid" 2>/dev/null || true
wait "$pid" 2>/dev/null || true
log "case8 producer-killed"

log DONE
