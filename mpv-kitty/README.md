# mpv-kitty — `t=s` file transport for Termux

This directory patches MPV `v0.42.0` (`b0841e8`) so `--vo=kitty
--vo-kitty-use-shm=yes` works on Android/Bionic, where `shm_open` does not
exist. Nothing here touches the Termux APK, Gradle, or the release workflow.

## What the patch changes

`patches/vo_kitty.c.patch` (unified diff against MPV `v0.42.0`) adds an
`#if defined(__ANDROID__)` branch to `video/out/vo_kitty.c`:

* `--vo-kitty-use-shm=yes` emits
  `ESC_Ga=T,t=s,f=32,s=W,v=H,C=1,q=2,m=0;<base64(path)>ESC\`
  (`m=0`: the payload is the whole path, no continuation).
* Frame file: `uint64 BE seq` (`frame+1`, never 0) followed by exactly
  `W*H*4` BGRA bytes; total size `8 + W*H*4`. BGRA (bytes B,G,R,A) is the
  little-endian `uint32 0xAARRGGBB` that the terminal copies straight into an
  `ARGB_8888` Bitmap with `copyPixelsFromBuffer`. This is a paired extension:
  the spec's RGBA byte order would swap red and blue on that path.
  `--vo-kitty-use-shm=no` still emits RGB24 and is untouched.
* Four reusable files under `$TMPDIR`:
  `$TMPDIR/mpv-kitty-<pid>-<slot>` and `<path>.ack`.
  `open(O_CREAT|O_EXCL|O_RDWR|O_CLOEXEC|O_NOFOLLOW, 0600)`, one `ftruncate`,
  one `mmap(MAP_SHARED)` per VO lifetime. No `shm_open`/`shm_unlink` on Android.
* Sibling `<path>.ack` is created/truncated to 8 bytes. Before a slot is
  reused, MPV waits for `ack >= last seq in that slot` (equivalent to
  `ack >= seq - ring` when the slot comes round again), with a 2 s timeout:
  on timeout it logs and continues so the VO cannot hang.
* `close_shm`/`free_bufs`/`uninit` munmap, close and unlink frame + ack files.
* The POSIX/shm path and `--vo-kitty-use-shm=no` (Base64 over PTY) are
  unchanged.

## Build (CI only — no local compilation)

Workflow: `.github/workflows/rgba-direct-mpv.yml` on this repository. It:

1. checks out `termux-pacman/termux-packages` at `ca52db5`;
2. downloads the upstream MPV tarball and verifies
   `bcfebbfa2b65a6d88dc97ea18117831072373e38b5785a2afb874ed4df5070dd`;
3. applies `mpv-kitty/patches/vo_kitty.c.patch` with `patch -p1`;
4. installs `mpv-kitty/build.sh` as `packages/mpv-kitty/build.sh`;
5. runs, inside `ghcr.io/termux/package-builder`:

   ```sh
   ./scripts/run-docker.sh ./build-package.sh --format pacman -I -a aarch64 mpv-kitty
   ```

6. uploads `mpv-kitty-0.42.0-2-aarch64.pkg.tar.*` as artifact
   `mpv-kitty-rgba-aarch64`.

`build.sh` sets `provides=mpv=0.42.0`, `conflicts=mpv`, `replaces=mpv`, so
`pacman -U` retires the stock package.

## Install on the phone

Run from a Termux shell, after backing up the stock package:

```sh
# backup (stock mpv 0.42.0-0)
pacman -Q mpv > /sdcard/Download/mpv-stock-version.txt
pacman -Ql mpv > /sdcard/Download/mpv-stock-files.txt
mkdir -p /sdcard/Download/mpv-stock-backup
tar -czf /sdcard/Download/mpv-stock-backup/files.tar.gz \
  -C "$PREFIX" $(pacman -Ql mpv | awk '{print $2}' | sed "s|^$PREFIX/||" | tr '\n' ' ')

# install downloaded artifact
pacman -U --noconfirm /sdcard/Download/mpv-kitty-0.42.0-1-aarch64.pkg.tar.zst
mpv --version
mpv --no-config --list-options | grep vo-kitty-use-shm
```

## Rollback

```sh
# 1. remove patched package and reinstall the stock one from the repo
pacman -R --noconfirm mpv-kitty
pacman -S --noconfirm mpv

# 2. if the repo is unavailable, restore the backed-up files
tar -xzf /sdcard/Download/mpv-stock-backup/files.tar.gz -C "$PREFIX"
```

If a stock package file is present in `$PREFIX/var/cache/pacman/pkg/`,
`pacman -U --noconfirm <cached mpv-0.42.0-0-*.pkg.tar.zst>` is the cleanest
rollback. Do not remove unrelated packages.

## Verification

Device A/B results for this branch are reported in the task handoff; no
`RESULTS.md` is shipped here.
