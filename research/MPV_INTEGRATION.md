# MPV_INTEGRATION

## Versión y receta actuales

- MPV `0.42.0` (`b0841e8...`), paquete Termux `mpv 0.42.0-0`; FFmpeg `9.1-1`.
- Receta `termux-pacman/termux-packages` @ `ca52db5` (2026-12-02).
- `packages/mpv/build.sh`: `-Dandroid-media-ndk=disabled`, sin tocar
  `posix-shm`.
- `x11-packages/mpv-x/build.sh`: enlaza `libandroid-shmem` (System V), también
  `-Dandroid-media-ndk=disabled`.
- `packages/mpv/mpv.conf`: **`vid=no`**.

## Por qué “sólo audio”

`mpv --vo=kitty video.mp4` carga `$PREFIX/etc/mpv/mpv.conf`, que desactiva el
vídeo. La solución no es un parche: usar `--no-config` o `--vid=1` después del
perfil.

## Por qué `--vo-kitty-use-shm=yes` falla

`meson.build` activa `HAVE_POSIX_SHM` sólo si
`cc.has_function('shm_open', prefix: '#include <sys/mman.h>')`. Bionic no
declara `shm_open` en ninguna API (probado 24–35), así que MPV compila sin SHM
y `preinit()` responde:

```
Shared memory support is not available on this platform.
```

Definir `HAVE_POSIX_SHM` a mano no sirve: enlaza símbolos inexistentes.

## Qué hace `vo_kitty` (v0.42.0)

- `draw_frame`: swscale a RGB24, `memcpy_pic` al buffer.
- Sin SHM: `av_base64_encode` de todo el frame y escritura en chunks de 4096 B.
- Con SHM: `shm_open("/mpv-kitty-%p")`, `ftruncate`, `mmap`, `t=s` con el
  path en Base64, `q=2`, `C=1`.
- `terminal_swapchain_wait()` espera al **hilo escritor**, no al consumidor.
  Con `q=2` no hay confirmación. El productor puede reutilizar el buffer
  mientras el terminal lo lee → tearing/corrupción potential.
- El nombre es fijo por `vo` y se reutiliza por frame; `shm_unlink` sólo en
  teardown.

## Qué funciona hoy (medido)

Con el parche de terminal `kitty-transport-optimizations.patch`:

- 360p24: 24,45 fps de throughput; reproducción real 15,225 s para 15 s;
  F 177 a los 7,4 s (≈23,9 fps visuales).
- La imagen ya no se congela en el frame 35 (reemplazo anónimo).

## Cambios necesarios para 720p/1080p

El PTY no da más de ~21 MB/s; 720p30 necesita 83 MB/s y 1080p30 186 MB/s.

### Ruta 1 — archivo privado + `t=s` (recomendada)

Parche a `vo_kitty.c`:

- Sustituir `shm_open`/`shm_unlink` por `open`/`unlink` de un archivo en
  `$TMPDIR` (`O_CREAT|O_EXCL|O_RDWR|O_CLOEXEC|O_NOFOLLOW`, 0600).
- `ftruncate` una vez por reconfiguración, no por frame.
- Mantener el `mmap` y escribir los píxeles.
- Enviar `t=s` con la **ruta** (Base64), no un nombre POSIX.
- Cerrar/unlink al destruir el VO; no por frame.
- Conservar `q=2`; opcionalmente añadir un ack negociado.

Receptor en Termux: validar ruta canónica bajo `$TMPDIR`, `O_NOFOLLOW`, `fstat`
uid/mode/tamaño, `read` (no mmap del productor) y límites. Ver `POSIX_SHM.md`.

### Ruta 2 — extensión descriptor

Añadir al protocolo una acción/capacidad propia: el terminal abre un socket,
MPV envía `memfd` por `SCM_RIGHTS`, el terminal mapea y responde con un ack.
Ventaja: sin archivo ni nombre; menor latencia. Requiere cliente y servidor
emparejados y no rompe Kitty estándar si se negocia.

### MediaCodec

`-Dandroid-media-ndk=disabled` está en ambas recetas. Habilitarlo puede reducir
CPU de decodificación, pero si el frame acaba en CPU/RGB24 para Kitty, añade
copia/readback y no mejora el transporte. Medir antes de adoptar. La vía
interesante es MediaCodec → `AHardwareBuffer` → EGLImage, que exige una
extensión de render, no `vo=kitty` estándar.

## Empaquetado con pacman

- No romper `mpv`/`mpv-x`: crear un paquete `mpv-kitty-next` que reemplace a
  `mpv` con `provides=("mpv=$pkgver")` y `conflicts=("mpv")`, o subir un parche
  a la receta existente.
- Fijar el commit de `termux-packages` y el SHA-256 del source.
- Verificar `mpv --no-config --vo=help` y `--list-options` en el binario
  instalado.
- Probar `pacman -Syu` y rollback; el bootstrap es `pacman-android-7`.
- No publicar el paquete sin autorización.

## Verificación mínima

```sh
mpv --no-config --vo=help | grep kitty
mpv --no-config --vo=kitty --vo-kitty-use-shm=no --frames=60 \
    --vo-kitty-width=360 --vo-kitty-height=640 video.mp4
```

Capturar pantalla a mitad y comprobar el número de frame; el tiempo total no
basta.
