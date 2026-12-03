# REFERENCES — fuentes fijadas

## Proyecto

- `termux-apkc`: https://github.com/Leonisaurov/termux-apkc @ `1e7a3db`
- `apkc`: https://github.com/Leonisaurov/apkc @ `e7bfd01`
- `apkc-deps`: https://github.com/Leonisaurov/apkc-deps @ `753a1a4` (pin del
  proyecto); instalado `20b3fa3` (docs-only sobre el pin)
- Bootstrap: `termux-pacman/termux-packages`
  `bootstrap-2026.11.29-r1+pacman.android-7`
- Recetas: `termux-pacman/termux-packages` @ `ca52db5` (2026-12-02)

## Motor de terminal

- `PickleHik3/termux-launcher` @ `67794593008a8b4e6cac1274085aaeb9347d1976`
- Ramas de referencia (no fijadas): `fix/terminal-output-flood` (`706f27692`),
  `exp/wayland-ahb` (`9d670f3c1`), `feat/wayland-display` (`9c72a8646`),
  `exp/wayland-turnip` (`975f6632c`).
- `MadameLabs/termux-launcher` @ `6f193b9` (sigue sin `t=s`, Canvas,
  `ByteArrayOutputStream`).

## Especificaciones

- Kitty graphics protocol: https://sw.kovidgoyal.net/kitty/graphics-protocol/
- Kitty `graphics.c` (SIGBUS, cuota): `sources/kitty/kitty/graphics.c`
  - `read_img_file`: “for files the data is copied rather than mmap()ed … SIGBUS”
  - `apply_storage_quota`: `DEFAULT_STORAGE_LIMIT 320 MiB`
- MPV `vo_kitty`: `sources/mpv/video/out/vo_kitty.c`
- MPV swapchain: `sources/mpv/video/out/terminal_swapchain.c`
- MPV meson: `sources/mpv/meson.build:1057-1060`

## Memoria compartida

- Bionic `bits/posix_limits.h`: `_POSIX_SHARED_MEMORY_OBJECTS` no disponible.
- NDK r29 `29.0.14206865` (probado API 24, 26, 30, 33, 35).
- Android NDK memory: https://developer.android.com/ndk/reference/group/memory
- AHardwareBuffer: https://developer.android.com/ndk/reference/group/a-hardware-buffer
- `libwrapdroid`: `sources/libwrapdroid/` (BSD-3)
- `libandroid-shmem`: `sources/libandroid-shmem/` (BSD-2)
- `termux-x11` Lorie buffer: `sources/termux-x11/lorie/src/main/cpp/lorie/`

## Herramientas

- Perfetto: https://perfetto.dev/
- FFmpeg: local `n9.1`; device `9.1`
- MPV manual: https://mpv.io/manual/master/
- SDK/NDK: `~/opt/android-sdk`, NDK `29.0.14206865`

## Documentos internos

- `audits/mpv-kitty-current.md`
- `audits/libwrapdroid-audit.md`
- `audits/kitty-protocol-audit.md`
- `DECISIONS.md`, `STATUS.md`, `TASKS.md`
- `results/device/ipc-probe.txt`, `results/device/shm-results.jsonl`
