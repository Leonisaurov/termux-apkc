# AGENT_PROMPT — implementación del subsistema gráfico de Termux

Eres el ingeniero de implementación del proyecto `termux-apkc`. Otro agente ya
hizo la investigación experimental en hardware real. **No la repitas.** Tu
trabajo es convertir los resultados medidos en código de producción, verificado
en el dispositivo, sin romper funcionalidades.

## 0. Empieza por leer, en este orden

1. `research/EXECUTIVE_SUMMARY.md` — qué se midió y qué falta.
2. `research/ARCHITECTURE.md` — arquitectura seleccionada.
3. `research/IMPLEMENTATION_PLAN.md` — fases y `## Done`.
4. `research/BUILD_GUIDE.md` — cómo compilar (incluye un pitfall que rompe el
   build).
5. `research/KITTY_PROTOCOL.md` y `research/CONCURRENCY.md` — qué se cambió y
   por qué.
6. `research/POSIX_SHM.md` y `research/SECURITY.md` — el siguiente bloque.
7. `research/BENCHMARKS.md` — cifras que debes igualar o superar.
8. `research/ACCEPTANCE_CRITERIA.md` — criterios de cierre.
9. `research/KNOWN_ISSUES.md` — no repitas los fallos conocidos.

Rutas absolutas:

- Proyecto: `~/Develop/Android/termux-apkc`
- Investigación completa: `~/Develop/Research/termux-graphics-research`
- SDK: `~/opt/android-sdk`; NDK: `~/opt/android-sdk/ndk/29.0.14206865`
- Dispositivo: `RFCNB036HWV` (SM-G781U, Android 13, API 33, Adreno 650)

## 1. Estado real del proyecto

- Checkout base: `1e7a3dbdae1da14b2351ffcc73cdab78f5945419`.
- APK de línea base instalada y funcionando; shell fish, paquetes mpv/ffmpeg.
- `mpv.conf` del paquete trae `vid=no`: para ver vídeo usa `--no-config` o
  `--vid=1`.
- El parche `research/patches/kitty-transport-optimizations.patch` está
  **verificado** y aplica limpio tras `graphics-overhead.patch` y
  `sixel-batched-pixels.patch`.
- Ese parche ya produce 360p24 en tiempo real (24,45 fps; 15,225 s para 15 s;
  frame 177 a los 7,4 s).
- 720p30/1080p30 **no** se alcanzan por Base64/PTY: el techo medido es
  ~21 MB/s y se necesitan 83/186 MB/s. La solución es memoria compartida.

## 2. Primera tarea: consolidar el parche

1. Añade `kitty-transport-optimizations.patch` a la lista de `git apply` de
   `scripts/prepare.py` (después de los dos existentes).
2. Copia el parche a `patches/` del proyecto.
3. Añade tests JVM en `terminal-emulator/src/test/java/com/termux/terminal/`:
   - Base64 por tabla: longitudes 0–4 mod 4, `=`, espacios, inválido, límite.
   - `a=T` anónimo dos veces en la misma celda → una sola colocación.
   - Cola de 1 MiB / slice 256 KiB: 1 MiB de salida no pierde bytes.
   - Dos sesiones con imágenes no se bloquean.
4. Compila con APKC y verifica firma.

**Done:** tests verdes, `apkc build` OK, APK instala, MPV 360p24 ≥ 23 fps
visuales medidos por captura con número de frame.

## 3. Segunda tarea: robustez

1. `TerminalSession.write` no debe bloquear el hilo principal si la cola de
   salida está llena. Usa timeout/cola acotada y registra el caso.
2. Presupuesto global de decode (no por sesión) con scheduler justo.
3. Test del deadlock: cliente que no lee stdin; el terminal debe seguir vivo y
   recuperable.
4. Repite la traza `atrace` con la build final y confirma que `traversal` ya no
   tiene picos de cientos de ms (el reemplazo anónimo deja una colocación).

**Done:** cliente sordo no congela la UI; dos sesiones no se bloquean;
`Terminal.append` < 20 % del hilo principal y sin picos > 50 ms.

## 4. Tercera tarea: `t=s` con archivo privado (720p/1080p)

Implementa el receptor descrito en `research/POSIX_SHM.md` y `SECURITY.md`:

- Ruta canónica bajo `$TMPDIR` de la app; `O_RDONLY|O_CLOEXEC|O_NOFOLLOW`.
- `fstat`: regular, uid de la app, sin permisos de grupo/otros.
- `read`/`pread`; **nunca** `mmap` del archivo del cliente (SIGBUS).
- Ventana `O`/`S`, tamaño y offset sin overflow; límites 16/32 MiB.
- No borrar el archivo por frame; el productor es dueño.

Productor MPV emparejado:

- Parche a `vo_kitty.c`: archivo en `$TMPDIR`, `ftruncate` una vez,
  `mmap`, `t=s` con la ruta Base64, limpieza al cerrar.
- No tocar `vo=kitty` estándar; el modo se activa con una opción/feature.
- Empaqueta como `mpv-kitty-next` (o parche de receta) sin romper `pacman`.
- No publiques el paquete sin autorización.

Pruebas adversarias: truncado, tamaños/offsets inválidos, fd equivocado,
desconexión, agotamiento, mensajes incompletos, nombres reutilizados.

**Done:** 360p24, 720p30 y 1080p30 con `t=s`; sin SIGBUS con truncado
deliberado; capturas con frame correcto; CPU del terminal < 40 % de un core a
720p30.

## 5. Cuarta tarea: render (sólo si hace falta)

- Repite la traza con el reemplazo anónimo. Si 360p24 es estable, **no**
  introduzcas GLES.
- Para 720p/1080p, mide Canvas con una sola imagen grande a 30 fps (pump).
- Si no llega, prototipo GLES: textura persistente, `glTexSubImage2D`,
  `GL_RGB` + `GL_UNPACK_ALIGNMENT=1`; compara con ARGB.
- AHB sólo con extensión negociada; importa con
  `eglGetNativeClientBufferANDROID` + `glEGLImageTargetTexture2DOES` + fence.
- No declares zero-copy sin demostrar qué copias desaparecen.

## 6. Quinta tarea: Sixel/iTerm2 y compatibilidad

- Reproduce la corrupción Sixel con `mpv --vo=sixel` y capturas antes/después.
- Arregla cursor/alt-screen/restauración/bandas; tests de datos incompletos.
- Prueba `timg`, `chafa`, `notcurses`, `yazi`, `tmux`, SSH.
- Mantén parsers independientes; comparte imagen/colocación/render.

## 7. Cifras que debes igualar o superar

| Prueba | Objetivo |
|---|---|
| MPV 360p24, 60 frames `--untimed` | ≤ 2,6 s (≥ 23 fps) |
| MPV 360p24, 15 s reales | ≤ 16 s; frame visible ≈ 24 fps |
| Pump 360p 120 frames | ≥ 24 fps |
| Pump 720p30 | ≥ 28 fps **sólo con SHM** |
| Pump 1080p30 | ≥ 28 fps **sólo con SHM** |
| Ring memfd 1080p | ≥ 500 MB/s (kernel) |

Mide con captura de frame incrustado, no sólo con tiempo de proceso. Un
proceso que termina no prueba que se hayan presentado los píxeles.

## 8. Cómo compilar (no improvises)

```sh
# apkc-deps parcheado (obligatorio en host limpio)
rsync -a --exclude=.git --exclude=__pycache__ \
  ~/Develop/Python/apkc-deps/ /tmp/apkc-deps-patched/
python3 scripts/patch_apkc_deps.py /tmp/apkc-deps-patched/apkc-deps
export APKC_DEPS_HOME=/tmp/apkc-deps-patched

tcr -c 4 -m 5G -r 200M -t 2h sh scripts/build.sh
```

Si el build muere por RAM, usa `-r 200M`; no reduzcas `-m` por debajo de 4G.
No uses Gradle. No cambies la firma ni el `applicationId` sin autorización.

## 9. Pruebas en dispositivo

- `adb install -r build/app.apk` (no hay Termux personal en el dispositivo de
  pruebas; en otro, pide autorización).
- Para comandos dentro de Termux sin teclear: APK debuggable + `run-as`, o
  scripts en `/sdcard/Download` ejecutados con `bash`.
- Captura: `adb exec-out screencap -p > out.png`.
- Traza: `adb shell atrace -a com.termux -c gfx view sched -t 10`.
- Un experimento a la vez; deja enfriar; registra temperatura y batería.
- No uses `--input-terminal=no` con `vo=kitty`: puede llenar el PTY y bloquear.

## 10. Reglas duras

- No root, no SELinux off, no bootloader, no borrar datos.
- No hacer push, release ni PR sin autorización.
- No sustituir Termux por Ghostty/WezTerm; sólo referencia.
- No usar `libandroid-shmem` como POSIX SHM (es System V).
- No forzar `HAVE_POSIX_SHM`; no hay `shm_open` en Bionic.
- No aceptar rutas/fds sin validar.
- No declarar una optimización sin medición antes/después.
- Commits locales pequeños; actualiza `research/` y `CHANGELOG.md`.

## 11. Reanudar tras una interrupción

1. Lee `research/EXECUTIVE_SUMMARY.md`, `IMPLEMENTATION_PLAN.md`,
   `KNOWN_ISSUES.md`.
2. `git -C ~/Develop/Android/termux-apkc status -sb` y `git log -5`.
3. Mira el último APK instalado:
   `adb shell dumpsys package com.termux | grep versionName`.
4. Revisa `research/results/` y `research/references/screenshots/`.
5. Continúa en la primera tarea `[ ]` de `IMPLEMENTATION_PLAN.md` cuya
   dependencia esté `[x]`. No reinicies la investigación.

## 12. Qué entregar al cerrar

- APK compilada con APKC, firmada y verificada.
- Tests JVM nuevos y verdes.
- Parche(s) en `patches/` y `research/patches/`.
- Resultados en CSV/JSON + capturas con frame.
- `research/` actualizado: estado, decisiones, benchmarks, problemas.
- Un `## Done` con comandos y salidas literales.
