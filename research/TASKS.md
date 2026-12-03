# TASKS — grafo de trabajo

Estados: `[ ]` pendiente · `[~]` en curso · `[x]` hecho · `[!]` bloqueado.

## Fase 0 — Entorno y línea base

- [x] T000 Identificar host, SDK/NDK, herramientas, dispositivo y repos.
- [x] T001 Crear estructura de investigación y documentación base.
- [x] T002 Perfilar dispositivo (SoC, GPU, GLES, Vulkan, RAM, pantalla, térmica).
- [x] T003 Sonda nativa: memfd, sellos, shm_open, SysV, ASharedMemory, AHB,
      SCM_RIGHTS, Media NDK. Evidencia en `results/device/ipc-probe.txt`.
- [x] T004 Clonar y fijar fuentes; manifiesto de commits.
- [x] T005 Compilar APK de línea base con APKC.
  - [x] Resolver choque de styleables AppCompat/Material (D001).
  - [x] Completar dex/javac y firmar (host con poca RAM: usar `-r 256M`).
  - [x] Registrar SHA-256 y log en `builds/MANIFEST.md`.
- [x] T006 Instalar APK y verificar arranque y shell (paneles: smoke test del repo).
- [x] T007 Generar clips sintéticos y verificarlos por hash.

## Fase 1 — Reproducción del problema

- [x] T010 Instalar mpv/ffmpeg en Termux (pacman) y registrar versiones.
- [x] T011 Reproducir `mpv --vo=kitty` (sólo audio) y aislar `vid=no`.
- [x] T012 Reproducir la variante que muestra vídeo y medir FPS/velocidad.
- [x] T013 Probar `--vo-kitty-use-shm=yes` (rc=2; falta capturar el texto exacto en stdout).
- [ ] T014 Reproducir Sixel y documentar el estado visual roto.
- [x] T015 Medir baseline `--vo=null` (360 frames en 0,588 s); tct/unicode pendiente.
- [~] T016 Capturar atrace del pipeline (Perfetto binario no instalado).

## Fase 2 — Memoria compartida

- [x] T020 Benchmark Base64 vs archivo mmap vs memfd+SCM_RIGHTS vs ASharedMemory,
      con productor y consumidor en procesos separados.
- [~] T021 Prototipo `t=s` archivo asíncrono + ring (hecho); broker memfd JNI pendiente.
- [~] T022 Auditar libwrapdroid (hecho); adaptar/endurecer pendiente (modo, O_RDONLY, UAF, doble free,
      CLOEXEC, cuotas, memfd fallback API<30) y medir.
- [x] T023 Prototipo de archivo privado + `t=s` (renderiza 720p/1080p; ~15 fps a 720p).
- [ ] T024 Pruebas de seguridad: truncado, tamaños/offsets inválidos, fd corrupto,
      OOM, agotamiento de fds, desconexión, nombres reutilizados, mensajes
      incompletos.
- [ ] T025 Comparar semántica O_CREAT/O_EXCL/O_RDONLY/O_RDWR/O_TRUNC/unlink/ftruncate.

## Fase 3 — Sincronización

- [~] T030 Ring de 8 archivos probado; falta ack de consumo y doble/triple buffer con fences.
- [ ] T031 Consumidor lento deliberado: detectar tearing, mezcla y reutilización.
- [ ] T032 Confirmación de consumo vs `q=2`; medir latencia real.
- [ ] T033 Diseñar extensión negociada (capacidades + fences) sin romper Kitty.

## Fase 4 — Protocolo y render

- [ ] T040 Matriz de compatibilidad Kitty (`t=d/f/t/s`, `a=q/T/p/d`, `f=24/32/100`, `S`, `O`, `i`, `m`, `q`).
- [x] T041 Sixel: chafa renderiza; MPV aborta por libsixel (no terminal).
- [~] T042 iTerm2: PNG renderiza; chafa envía TIFF y no se decodifica.
- [ ] T043 Prototipos de render: Canvas actual, bitmap reusable, GLES RGB24/RGBA,
      AHardwareBuffer/EGLImage.
- [ ] T044 Medir y elegir ruta; documentar copias eliminadas y restantes.

## Fase 5 — MPV y paquetes

- [ ] T050 Auditar receta mpv/mpv-x actual y versión instalada real.
- [ ] T051 Compilar MPV con transporte emparejado y verificar features runtime.
- [ ] T052 Empaquetar por pacman sin romper dependencias; probar upgrade/rollback.
- [ ] T053 Evaluar MediaCodec/Media NDK y su efecto real en este pipeline.

## Fase 6 — Benchmarks y cierre

- [~] T060 Matriz 360p24 y 720p30/1080p30 medidas; 60/1440p/4K pendientes.
- [ ] T061 Medir FPS productor/consumidor/presentado, drops, latencia, p50/p95/p99,
      CPU, GPU, PSS, heaps, GC, fds, temperatura.
- [ ] T062 Pruebas de compatibilidad: timg, chafa, notcurses, yazi, tmux, SSH.
- [ ] T063 Regresiones: sesiones, paneles, rotación, background, scrollback,
      selección, teclado.
- [ ] T064 Auditoría de licencias y manifiesto de procedencia.
- [~] T065 Handoff completo; prompt y checkout en curso.

## Dependencias

```
T005 → T006 → T010 → T011..T016
T005 → T020..T025 (prototipos nativos no dependen del APK)
T020 → T030..T033
T040..T044 en paralelo con T020 (fuentes)
T043 → T060 (necesita render elegido)
T050..T053 en paralelo (host/paquetes)
T060..T063 → T064 → T065
```
