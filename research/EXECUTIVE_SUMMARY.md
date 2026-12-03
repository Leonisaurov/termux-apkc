# Executive Summary — Termux Graphics Next Generation

Fecha: 2026-12-02. Dispositivo: Samsung SM-G781U (`RFCNB036HWV`), Android 13
(API 33), arm64-v8a, Snapdragon 865, Adreno 650, 5.5 GB RAM, 1080×2400 @120 Hz.
Sin root. APK compilada con APKC.

## Resultado principal

El objetivo obligatorio —**360×640 @ 24 FPS sin reducir calidad y sin
corrupción**— se alcanza en el dispositivo físico con tres cambios medidos en el
motor de terminal:

1. **Cola PTY de 1 MiB y slice de drenaje de 256 KiB** (antes 64 KiB/16 KiB).
2. **Decodificador Base64 por tabla** en la ruta de streaming (4 chars → 3
   bytes), en lugar del acumulador bit a bit.
3. **Reemplazo de fotogramas anónimos `a=T` en el mismo anclaje**: cuando un
   cliente de vídeo (MPV `vo=kitty`) envía un frame sin `i=`, se elimina la
   colocación anónima anterior en esa celda en vez de acumular una por frame.

Parche reproducible: `patches/kitty-transport-optimizations.patch`
(aplica después de `graphics-overhead.patch` y `sixel-batched-pixels.patch`).

## Medidas antes/después (mismo clip, mismo teléfono)

Clip determinista H.264 360×640@24, 360 frames, con número de fotograma
incrustado (`results/clips/frameid-360x640-24fps.mp4`).

| Configuración | Resultado |
|---|---|
| Línea base APKC + MPV de Termux, `--no-config --vid=1 --vo=kitty` | **360 frames en 76,15 s = 4,73 fps**; la imagen visible se detenía hacia el frame 35 |
| + cola 1 MiB / slice 256 KiB (4 ms de budget) | **120 frames en 4,79 s = 25,05 fps** (pump sintético 360p) |
| + reemplazo anónimo | **120 frames en 4,39 s = 27,35 fps** (pump) |
| MPV real, 60 frames `--untimed` | **2,454 s → 24,45 fps** |
| MPV real, reproducción normal de 15 s | **15,225 s** (98,5 % tiempo real); a los 7,4 s mostraba **F 177/359** ≈ 23,9 fps visuales |

El fotograma visible se verificó por captura de pantalla (`traces/screenshots/`),
no sólo por tiempo de proceso.

## Causa raíz de la lentitud original

1. **Configuración**: la receta de Termux instala `mpv.conf` con `vid=no`. Por
   eso `mpv --vo=kitty video.mp4` sólo reproduce audio. No es un fallo de Kitty.
2. **Transporte**: cada frame viaja como Base64 por el PTY. Con la cola de
   64 KiB y slices de 16 KiB, el handoff lector→hilo principal limitaba el
   consumo a ~4 MB/s. A 360p24 hacen falta ~22 MB/s de Base64.
3. **Presupuesto de píxeles**: `placeKittyGraphics` limita los bitmaps no
   almacenados a 32 MiB. A 360×640×4 B = 921.600 B/frame, sólo caben 36
   frames. MPV no envía `i=` ni borra, así que la imagen se congelaba en el
   frame 35 mientras MPV seguía escribiendo. El reemplazo anónimo lo corrige.
4. **Base64**: el decodificador bit a bit consumía una fracción relevante del
   hilo principal; la tabla reduce `Terminal.append` a ~9 % del tiempo.

## Límites medidos

Con el arreglo, el techo del transporte Base64/PTY en este teléfono es
~21–22 MB/s de píxeles RGB:

| Perfil | Píxeles/s necesarios | Medido (pump) | Veredicto |
|---|---|---|---|
| 360×640@24 | 16,6 MB/s | 27,35 fps (18,9 MB/s) | ✅ objetivo cumplido |
| 720×1280@30 | 82,9 MB/s | 8,00 fps (22,1 MB/s) | ❌ Base64 insuficiente |
| 1920×1080@30 | 186,2 MB/s | 3,34 fps (20,8 MB/s) | ❌ Base64 insuficiente |

**Conclusión:** 360p24 se resuelve con optimizaciones del parser/cola. 720p y
1080p exigen **memoria compartida** para los píxeles; el PTY sólo debe llevar
el comando.

## Memoria compartida medida (procesos separados, device)

Arnés: `prototypes/shm-bench/shm_bench.c`; datos:
`results/device/shm-results.jsonl`.

| Transporte | Throughput mediano | Latencia p50 (360p / 1080p) |
|---|---|---|
| Base64 por socket | ~91 MB/s | 5,4 ms / 62,8 ms |
| Archivo privado + `mmap(MAP_SHARED)` | 132–205 MB/s | 4,0 ms / 20,7 ms |
| `memfd` + `SCM_RIGHTS` por frame | 214–240 MB/s | 2,6 ms / 23,4 ms |
| Anillo `memfd` 3 slots + secuencias | **364–514 MB/s** | 2,2 ms / 19,9 ms |
| Anillo `ASharedMemory` | 333–511 MB/s | 2,2 ms / 19,9 ms |

Sondas del dispositivo: `shm_open` **no existe** en Bionic (API 24–35);
`memfd_create`+sellos **sí**; SysV `shmget` **no** (ENOSYS);
`ASharedMemory` **sí** pero `ftruncate` falla EINVAL; `AHardwareBuffer`,
`SCM_RIGHTS` y Media NDK **sí**; `/dev/ashmem` denegado sin root.

## Arquitectura recomendada

- **Corto plazo (compatible)**: mantener Base64/PTY para 360p; aplicar el
  parche de cola/slice/tabla/reemplazo. Es lo que ya funciona y está medido.
- **Siguiente**: `t=s` respaldado por **archivo privado** dentro de
  `$TMPDIR`, con ruta canónica validada, `O_NOFOLLOW`, `fstat`, tamaño/rango y
  lectura (no mmap del productor) para evitar SIGBUS. Requiere un MPV
  emparejado que escriba el archivo y emita `t=s` con la ruta.
- **Máximo rendimiento (extensión negociada)**: `memfd`+`SCM_RIGHTS` o anillo
  de 3 slots, con un comando de control por socket JNI; no es Kitty estándar y
  debe negociarse por capacidades.
- **No** sustituir Termux ni integrar Ghostty. No usar `libandroid-shmem`
  (System V) como POSIX SHM.

## Entregables

- `handoff/` — 23 documentos con hechos, medidas, riesgos y plan.
- `patches/kitty-transport-optimizations.patch` — parche de producto verificado.
- `prototypes/` — sonda IPC, `kitty_pump`, `shm_bench`.
- `results/` y `traces/` — datos crudos y capturas del oráculo.
- `~/Develop/Android/termux-apkc/research/` — proyecto preparado y prompt del
  segundo agente.

## Prototipo `t=s` archivo asíncrono + ring (medido)

- Receptor que acepta una **ruta** bajo `$TMPDIR`; lectura y conversión en el
  hilo decodificador; productor con ring de 8 archivos.
- **720p renderiza** (captura `2026-12-02-ts-720p.png`).
- **1080p renderiza** (captura `2026-12-02-ts-1080p.png`), probado a 5 fps.
- 720p 120 frames a 30 fps: productor 4,000 s; `Kitty.produce`=59 en 8 s →
  **~15 fps efectivos**. El cuello es el pipeline decode/colocación, no la
  lectura ni el transporte.
- Parche: `patches/ts-file-async-prototype.patch` (prototipo, no release).

## Sixel e iTerm2 (medido)

- `chafa --format sixel` renderiza correctamente y restaura el prompt
  (`traces/screenshots/2026-12-02-chafa-sixel.png`).
- `mpv --vo=sixel` aborta con SIGABRT por una aserción de **libsixel**
  (`vo_sixel.c:464`), no por el parser del terminal; el terminal queda intacto.
- `chafa --format iterm` devuelve 0 pero no muestra imagen: el receptor OSC
  1337 necesita investigación.

## Incertidumbres

- Las pruebas finales son una sola corrida por configuración; faltan repeticiones
  térmicas controladas (se documenta en `BENCHMARKS.md`).
- Sixel/iTerm2 no se han reproducido aún en dispositivo; el análisis es de
  código y queda como tarea del segundo agente.
- La ruta GPU/`AHardwareBuffer` no está integrada; sólo se midió el transporte.
- El parche no incluye tests JVM nuevos; el handoff exige añadirlos antes de
  producción.
