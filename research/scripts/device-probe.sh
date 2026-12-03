#!/data/data/com.termux/files/usr/bin/bash
# Device-side diagnostics for the Termux graphics investigation.
set -u
export PATH="$PREFIX/bin:$PATH"
exec > /sdcard/Download/probe.out 2>&1
echo "== date"; date -Is
echo "== termux prefix"; echo "$PREFIX"
echo "== uname"; uname -a
echo "== mpv"; mpv --version | head -6
echo "== ffmpeg"; ffmpeg -version 2>/dev/null | head -3
echo "== vo help"; mpv --no-config --vo=help 2>&1 | head -40
echo "== kitty options"; mpv --no-config --list-options 2>/dev/null | grep -i kitty
echo "== shm-related options"; mpv --no-config --list-options 2>/dev/null | grep -i -E "shm|swapchain" | head -20
echo "== mpv.conf"; cat "$PREFIX/etc/mpv/mpv.conf" 2>/dev/null | tail -5
echo "== packages"; pacman -Q mpv ffmpeg 2>/dev/null
echo "== libraries"; ldd "$PREFIX/bin/mpv" 2>/dev/null | grep -i -E "shm|android|placebo|ass" | head
echo "== done"
