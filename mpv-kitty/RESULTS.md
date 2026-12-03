# Resultados en dispositivo — 2026-12-03

Dispositivo `RFCNB036HWV` (SM-G781U, Android 13/API 33), sin root, SELinux
intacto, `Thermal Status: 0`, batería 85 %. Un solo experimento a la vez.

## CI y artefacto

* Rama: `feat/mpv-kitty-ci` (clone limpio de `origin/main` @ `1e7a3db`).
* Commit de la rama: `0ff5d0a`.
* Run: https://github.com/Leonisaurov/termux-apkc/actions/runs/47073977790
  (verde, 4m33s, job `144140284605`).
* Artefacto: `mpv-kitty-aarch64` →
  `mpv-kitty-0.42.0-1-aarch64.pkg.tar.xz`, SHA-256
  `435a67b55182c48fa32007dc2723676421dd9ce9163b5def13ab66c391e7ef2e`.
* `.PKGINFO`: `pkgname=mpv-kitty`, `pkgver=0.42.0-1`, `replaces=mpv`,
  `conflict=mpv`, `provides=mpv=0.42.0-0`.

## Instalación

`pacman -U --noconfirm` con `replaces=mpv` no retiró el stock automáticamente
(`--noconfirm` responde “N” a “Remove mpv?”), así que se hizo backup y se
retiró el stock primero:

```sh
pacman -Q mpv                         # mpv 0.42.0-0
pacman -Ql mpv > /sdcard/Download/mpv-stock-files.txt
# /sdcard/Download/mpv-stock-backup/mpv-0.42.0-0-aarch64.pkg.tar.xz (+ .sig)
pacman -R --noconfirm mpv
pacman -U --noconfirm /sdcard/Download/mpv-kitty-0.42.0-1-aarch64.pkg.tar.xz
```

Verificación: `pacman -Q mpv-kitty` → `mpv-kitty 0.42.0-1`;
`mpv --version` → build `Dec 2 2026 09:19:49`;
`mpv --no-config --list-options | grep vo-kitty-use-shm` presente.
`pacman -Qp <backup>` → `mpv 0.42.0-0` (artefacto de rollback válido).

## Prueba del vídeo del usuario

Comando exacto del contrato, con `/sdcard/Download/videoplayback_72.mp4`
(360×640@24, 13,58 s):

```sh
mpv --no-config --vo=kitty --vo-kitty-use-shm=yes --no-terminal --really-quiet \
    /sdcard/Download/videoplayback_72.mp4
```

| modo | corrida | tiempo | rc | stderr |
|---|---|---:|---:|---:|
| `shm=yes` | aceptación | 14 167 ms | 0 | 0 B |
| `shm=no` | fallback | 14 088 ms | 0 | 0 B |
| `shm=yes` | con log verbose | 14 078 ms | 0 | 0 B |

Línea base con el mpv stock (`shm=no`): 14 041 ms. No hay regresión de
tiempo: `t=s` está a ~0,1–0,4 s del stock (ruido de sincronización/audio).
No aparece `ACK timeout` en ninguno de los logs.

Captura a media reproducción: `results/2026-12-03-mpv-ts-360p24-shm-mid.png`
(imagen completa, sin desgarros ni corruzione). El clip del usuario no lleva
contador incrustado; para contar frames se usaron los clips sintéticos.

## Evidencia de protocolo

* APC capturada (`results/mpv-ts-apc.bin`, decodificada en host):
  `Ga=T,t=s,f=24,s=320,v=240,C=1,q=2,m=0;` +
  base64 de `/data/data/com.termux/files/usr/tmp/mpv-kitty-776-0`.
* Slot real durante la reproducción: tamaño `230408` B =
  `8 + 320*240*3`; cabecera `0000000000000001`, `...0002`, etc.
* `.ack` del PID real avanzando: `0x15 → 0x3d → 0x61 → 0x85 → 0xad →
  0xd9 → 0xfd → 0x102` en ~9 s (muestreo cada segundo). Backpressure real.
* `p->frame_seq` nunca 0; archivos y `.ack` se desligan al terminar (no
  quedan `mpv-kitty-*` en `$TMPDIR`).

## Clips adicionales (VO forzado a la resolución del clip)

| clip | tiempo | resultado |
|---|---:|---|
| 720p30, 15 s | 15 366 ms | captura F 340 / 00:00:11.333, imagen limpia |
| 1080p30, 15 s | 19 650 ms | captura F 276, imagen limpia; más lento que tiempo real (decodificación/Bitmap en teléfono, no ACK) |
| 720p60, 15 s | 17 820 ms | captura F 624 / 00:00:10.400, imagen limpia |

Capturas: `results/2026-12-03-mpv-ts-720p30-mid.png`,
`results/2026-12-03-mpv-ts-1080p30-mid.png`,
`results/2026-12-03-mpv-ts-720p60-mid.png`.
Ningún `ACK timeout`, `stderr` vacío, `pidof mpv` vacío al terminar.

## Estabilidad y rollback

* `logcat -d -t 2000 | grep -iE 'SIGBUS|FATAL EXCEPTION|ANR in'`: vacío.
* Termux vivo (`pidof com.termux` → `3320`) y shell operativo al cerrar.
* Rollback: `pacman -R --noconfirm mpv-kitty` y
  `pacman -U --noconfirm /sdcard/Download/mpv-stock-backup/mpv-0.42.0-0-aarch64.pkg.tar.xz`
  (o `pacman -S mpv`). No ejecutado para no perder el estado final.

## Deuda

* Un mpv de diagnóstico con stdout a `/dev/null` no recibe ACK y tarda
  ~2 s por reutilización de slot (correcto: backpressure + timeout); matar
  ese proceso dejó slots huérfanos del PID 946, eliminados y documentados.
  En uso normal el terminal sí escribe ACK y no hay timeouts.
* El contador de frames droppeados no se pudo extraer: `--really-quiet`
  suprime la línea de estado y `--log-file` no la registra. La fluidez se
  verificó con capturas con contador incrustado y con tiempo total.
