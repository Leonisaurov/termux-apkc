# Manifiesto de fuentes

Repositorios usados para la investigación, fijados a commits concretos. No se
modifican; los experimentos viven fuera de `sources/`.

| Directorio | Repositorio | Commit | Fecha del commit | Licencia | Uso |
|---|---|---|---|---|---|
| `termux-apkc/` | https://github.com/Leonisaurov/termux-apkc | `1e7a3db` (main) | 2026-12-03 | GPL-3.0-only (con avisos propios) | Proyecto principal; build APKC, parches, docs |
| `termux-launcher/` | https://github.com/PickleHik3/termux-launcher | `67794593008a8b4e6cac1274085aaeb9347d1976` | release v1.3.0 | GPL-3.0 | Motor de terminal fijado por UPSTREAMS.lock |
| `termux-launcher-madamelabs/` | https://github.com/MadameLabs/termux-launcher | `6f193b9c0017115c103bb71c08f9ba334a332b6a` | 2026-10-17 | GPL-3.0 | Comparación de fork |
| `libwrapdroid/` | https://github.com/green-green-avk/libwrapdroid | `e91919c` | — | BSD-3-Clause (+ uthash BSD) | Broker POSIX/SysV shm sobre memfd |
| `libandroid-shmem/` | https://github.com/termux/libandroid-shmem | `7f0bd7e` | — | BSD-2-Clause | Emulación System V con ashmem/ASharedMemory |
| `termux-x11/` | https://github.com/termux/termux-x11 | `85558c0` | — | GPL-3.0 | Referencia AHardwareBuffer/EGLImage/fences |
| `mpv/` | https://github.com/mpv-player/mpv | `b0841e8c4d156b8403dc1876c4cbd9011eb583f3` (v0.42.0) | — | LGPL-2.1-or-later | `vo_kitty`, swapchain, detección POSIX SHM |
| `kitty/` | https://github.com/kovidgoyal/kitty | `a60a3285c326d49ff9e7bd6725a8c53efac88f3f` | — | GPL-3.0 | Referencia normativa y aviso SIGBUS |

## Ramas de `PickleHik3/termux-launcher` no fijadas

El remoto tiene ramas con trabajo experimental que **no** está en el commit
fijado. Se conservan como referencia, no se integran sin evaluación:

| Rama | Último commit | Relevancia |
|---|---|---|
| `fix/terminal-output-flood` | `706f27692` (2026-11-01) | Parseo en turnos de 4 ms; ya presente en `6779459` (`DRAIN_BUDGET_NANOS`) |
| `exp/wayland-ahb` | `9d670f3c1` (2026-11-24) | Sondas AHardwareBuffer y mapeo por fd en la capa Wayland |
| `feat/wayland-display` | `9c72a8646` (2026-11-24) | Display Wayland; no es motor de terminal |
| `exp/wayland-turnip` | `975f6632c` (2026-11-24) | Presentador directo con Turnip |

## Procedencia de código

- Código de Termux/termux-launcher: GPL-3.0. Cualquier parche derivado debe
  distribuirse bajo GPL-3.0 y conservar avisos.
- `libwrapdroid`: BSD-3-Clause. Se puede reutilizar conservando copyright,
  condiciones y disclaimer. Las correcciones propuestas se documentan en
  `audits/libwrapdroid-audit.md`.
- `libandroid-shmem`: BSD-2-Clause. Reutilizable conservando aviso.
- MPV: LGPL-2.1-or-later. Los cambios a `vo_kitty.c` deben publicarse bajo LGPL
  si se distribuye el binario modificado; verificar la combinación con GPL del
  resto del paquete.
- Kitty: GPL-3.0. Sólo referencia; no se copia código.
- Termux:X11: GPL-3.0. Sólo referencia; no se integra el servidor X11.

## Notas

- Los repos se clonaron con `--filter=blob:none` para ahorrar espacio; los
  blobs se descargan bajo demanda.
- No se hizo push ni se modificó ningún remoto.
