# 2026-12-03 — `t=s` hardening: verificación en dispositivo

Dispositivo `RFCNB036HWV` (SM-G781U, Android 13, API 33). APK `feat/ts-security`,
commit local `3a92a94` + correcciones de esta sesión. Firma verificada con
`apksigner verify --verbose build/app.apk` → `Verified using v2 scheme: true`.
No se hizo push.

## Build e instalación

```
APKC_DEPS_HOME=/home/leonisauro/Develop/Research/termux-graphics-research/environment/apkc-deps-patched \
  /home/leonisauro/Develop/Research/termux-graphics-research/scripts/build-lock.sh \
  tcr -c 4 -m 5G -r 200M -t 2h sh scripts/build.sh
adb -s RFCNB036HWV install -r build/app.apk
```

Última salida literal: `[apkc] finished in 1m46.424682811s`, `[sign] ... valid to 2049-10-25`,
`Success`.

## Regresión real

| Prueba | Comando (dentro de Termux) | Salida |
|---|---|---|
| 360p24 real | `bash /sdcard/Download/mpv-360p24-secure.sh` | `rc=0 elapsed=16s`; captura `2026-12-03-360p24-secure-mid.png` muestra `F 147` a `00:00:06` (≈6,1 s × 24 ≈ 147) |
| `t=s` 720p30 ring 8 | `bash /sdcard/Download/device-ts-ack.sh 1280 720 120 30 8` | `done frames=120 seconds=4.000 fps=30.00`; 120 accepts / 120 acks / 0 error acks |
| `t=s` 1080p30 ring 8 | `bash /sdcard/Download/device-ts-ack.sh 1920 1080 120 30 8` | `done frames=120 seconds=4.000 fps=30.00`; 120 accepts / 120 acks / 0 error acks |

Logs crudos: `2026-12-03-mpv-360p24-secure.log`, `2026-12-03-ts-720p30-secure.log`,
`2026-12-03-ts-1080p30-secure.log`. Captura 1080p: `2026-12-03-1080p30-ts-secure-mid.png`.

## Adversarias

Script: `research/scripts/device-ts-adversarial.sh`; salida literal en
`2026-12-03-ts-adversarial-secure.log`:

```
D TermuxTsSecure: reject code=3 reason=symlink, FIFO or device rejected
D TermuxTsSecure: reject code=3 reason=symlink, FIFO or device rejected
D TermuxTsSecure: reject code=5 reason=size mismatch or short read
D TermuxTsSecure: reject outside-tmp path
D TermuxTsSecure: ack reject code=3
```

symlink, FIFO, truncado, ruta fuera de TMPDIR y `.ack` symlink rechazados; frame válido
aceptado y ackeado; productor asesinado a mitad sin crash. `touch /sdcard/Download/alive8.txt`
ejecutado después → terminal vivo. Sin `FATAL EXCEPTION` ni `SIGBUS`.

Hallazgo y fix de esta sesión: `open(O_RDONLY)` sobre un FIFO bloqueaba el worker; se añadió
`O_NONBLOCK` (`patches/java/TsSecureFile.java:109,148`). Además, los frames que el renderer
coalesciona y nunca dibuja no ackeaban: se añadió un watchdog de 500 ms que emite ack de error
(`patches/java/TsSecureFile.java`, `track`/`failAndUntrack`), y un presupuesto separado de
32 MiB para frames (`patches/ts-file-secure.patch` en `submitDecode`) con ack de error en el
rechazo de admisión. Sin esto, 1080p30 se estancaba en 84/120.

## Caso `s=3000,v=3000` (tamaño enorme)

**Lo rechaza el parser superior, no el helper.** `Command` parsea `s`/`v` con
`Integer.parseInt` (`src/com/termux/terminal/KittyGraphicsProtocol.java:2179-2180`) sin tope,
pero `uploadTargetFor` comprueba
`(long) width * height * 4L > MAX_DECODED_BYTES` en
`src/com/termux/terminal/KittyGraphicsProtocol.java:341` antes del dispatch:
`3000*3000*4 = 36.000.000 > 33.554.432` → `ENOSPC:decoded image exceeds session limit`.
Por eso no aparece el log `reject huge` del helper.

Para probar el helpersolo se envió `s=2600,v=2200` (`research/scripts/device-ts-huge.sh`):
`2600*2200*4 = 22.880.000 < 32 MiB` pasa el parser, pero
`2600*2200*3+8 = 17.160.008 > 16 MiB` supera el techo de transmisión del helper. Salida literal:

```
12-03 01:39:14.544  3311  3311 D TermuxTsSecure: reject huge s=2600 v=2200
```

## Logging

Los `Log.d("TermuxTsSecure", ...)` no están siempre activos: pasan por
`TsSecureFile.debug()` (`patches/java/TsSecureFile.java`), que usa
`Log.isLoggable("TermuxTsSecure", Log.DEBUG)`. Por defecto están apagados; se activan con:

```
adb -s RFCNB036HWV shell setprop log.tag.TermuxTsSecure DEBUG
adb -s RFCNB036HWV shell getprop log.tag.TermuxTsSecure   # DEBUG
```

Decisión: conservar tras flag en vez de borrarlos, porque son la única evidencia observable
de rechazos y acks en un canal que el productor no lee.

## Limpieza de huérfanos — semántica exacta y riesgo

`TsSecureFile.observe(path)` registra (máximo 64) la ruta canónica de cada frame leído con
éxito. `TsSecureFile.cleanupOrphans()` se llama solo desde `KittyGraphicsProtocol.shutdown()`
y `reset()` (`patches/ts-file-secure.patch:1500,1913`). Borra **únicamente** rutas que:

1. fueron leídas por esta sesión y siguen en el conjunto observado;
2. siguen resolviendo a su mismo `getCanonicalPath()` (si alguien las cambió, se omiten);
3. empiezan por `kitty-frame` (prefijo del productor);
4. son regulares, propiedad del uid de la app y con modo 0600, comprobado en un fd abierto
   con `O_RDONLY|O_CLOEXEC|O_NOFOLLOW`;
5. tras eso, borra `<ruta>` y `<ruta>.ack` con `Os.remove`.

Nunca escanea directorios. Riesgo documentado: si un productor sigue vivo cuando se ejecuta
`reset()` (por ejemplo, un `clear` del terminal durante una reproducción), pierde los archivos
que esta sesión había leído y su siguiente cuadro fallará. La semántica elegida es que el
productor es dueño de sus archivos mientras la sesión vive; la limpieza solo compensa que
`kitty_pump` no hace `unlink` al terminar.
