# MPV `t=s` — contrato para el parche de `vo_kitty`

Fecha: 2026-12-03. Receptor instalado: `feat/graphics-final`
(`TsSecureFile` + `KittyGraphicsProtocol`), APK
`32c3b80f672af53b9db2e9b07a791a3f20c4b5a36409a94f6694a73cb4237714`.

## Qué debe emitir MPV

Por frame, un APC:

```
ESC _ G a=T,t=s,f=24,s=<W>,v=<H>,C=1,q=2,m=0;<base64(path)> ESC \
```

- `path`: ruta absoluta **dentro del `$TMPDIR`** de Termux
  (`/data/data/com.termux/files/usr/tmp/...`).
- `m=0`: el payload es la ruta completa; no hay continuación.
- `q=2`: sin respuestas.
- `C=1`: no mover cursor.
- `f=24`: RGB24.

## Formato del archivo de frame

```
offset 0: uint64 BE seq        (frame+1, nunca 0)
offset 8: W*H*3 bytes RGB24
```

Tamaño total = `8 + W*H*3`. `TsSecureFile.read` exige tamaño exacto y
`seq != 0`.

## Ack

Archivo hermano `<path>.ack`, 8 bytes, big-endian. El terminal escribe el `seq`
**después de presentar** el frame. MPV debe:

1. Crear/truncar el `.ack` a 8 bytes (0600) al crear el slot.
2. Antes de reutilizar un slot, esperar `ack >= seq - ring` (o 0 si aún no
   hay anterior). Esto da backpressure real: si el terminal no presenta, MPV
   no pisa el frame.
3. No borrar el `.ack` por frame.

## Ring

- N = 4 (o 8) archivos reutilizables por VO:
  `$TMPDIR/mpv-kitty-<pid>-<slot>` y `.ack`.
- `open(O_CREAT|O_RDWR|O_CLOEXEC, 0600)`, `ftruncate(8 + W*H*3)` una vez,
  `mmap(MAP_SHARED)` una vez; reutilizar.
- Al destruir el VO: `munmap`, `close`, `unlink` de frame y ack.
- No usar `shm_open`/`shm_unlink` en Android: no existen en Bionic.

## Integración en `vo_kitty.c`

- `#if defined(__ANDROID__)` para la ruta archivo; conservar la ruta POSIX
  para otros sistemas.
- `create_shm`/`close_shm`/`free_bufs`/`preinit`/`draw_frame`/`flip_page`
  adaptados al ring.
- `--vo-kitty-use-shm=yes` activa el modo; si falla, error explícito.
- No cambiar el comportamiento `use-shm=no` (Base64/PTY).

## Build y paquete

- Fuente: MPV `v0.42.0` (`b0841e8...`).
- Preferir el build system de `termux-pacman/termux-packages` (Docker/NDK)
  para producir un `.pkg.tar.*` aarch64 compatible con el pacman instalado.
- Nombre `mpv-kitty` con `provides=mpv`, `conflicts=mpv`; o reemplazo directo
  con backup del paquete stock para rollback.
- Instalar con `pacman -U`; verificar `mpv --version` y
  `mpv --list-options | grep vo-kitty-use-shm`.

## Criterio de aceptación

- `mpv --no-config --vo=kitty --vo-kitty-use-shm=yes --no-terminal --really-quiet`
  con `videoplayback_72.mp4` (360×640@24, 13,58 s) termina en ~13,6 s y se ve
  fluido, sin saltos.
- `--vo-kitty-use-shm=no` sigue funcionando (fallback).
- 720p30/1080p30 y 720p60 con el MPV parcheado, si el tiempo lo permite.
- Sin SIGBUS/ANR; el terminal sigue vivo.
