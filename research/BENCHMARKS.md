# BENCHMARKS — metodología y resultados

Todo lo de este documento se midió en el dispositivo físico `RFCNB036HWV`
(SM-G781U), no en emulador. Fecha 2026-12-02. Sin root.

## Entrada determinista

`scripts/generate-test-videos.sh` genera H.264 con `drawtext` de
`frame_num`, timestamp y barra móvil. Manifiesto con SHA-256 en
`results/clips/manifest.tsv`.

| Clip | Frames | SHA-256 |
|---|---|---|
| `frameid-360x640-24fps.mp4` | 360 | `253a6dd39c6b5c92f52305a26d920be3078ccdddc8d0a41f00e9a11b69c69431` |
| `frameid-720x1280-30fps.mp4` | 450 | `bb44c1d69ca30503ea03995a73f0fe8b2a93ae74d05d15b634827f97b9456ebd` |
| `frameid-1920x1080-30fps.mp4` | 450 | `1204b9716e4fd33109e1827177f467debf062f10e28d73e23c75eaf5fd092cd9` |

Los clips se empujaron a `/sdcard/Download/` y se verificó el hash en el
teléfono.

## MPV

Versión instalada: `mpv 0.42.0-0`, `ffmpeg 9.1-1`. `vo=kitty` presente.
`mpv.conf` del paquete contiene `vid=no`.

Comando base (sin `vid=no`):

```sh
mpv --no-config --msg-level=all=warn --hwdec=no --profile=sw-fast \
    --vo=kitty --vo-kitty-use-shm=no --vo-kitty-alt-screen=no \
    --vo-kitty-width=360 --vo-kitty-height=640 \
    [--untimed --frames=360] /sdcard/Download/f360p24.mp4
```

| Prueba | Build | Resultado |
|---|---|---|
| 360 frames `--untimed` | línea base 1e7a3db | **76,15 s → 4,73 fps**; visible hasta ~frame 35 |
| 60 frames `--untimed` | optimizada | **2,454 s → 24,45 fps** |
| reproducción normal 15 s | optimizada | **15,225 s** (98,5 %); F 177 a los 7,4 s ≈ 23,9 fps |
| reproducción normal 15 s (2.ª) | optimizada | 15,246 s |
| reproducción normal 15 s (3.ª) | optimizada | 15,750 s |

La cifra de fps visuales sale del número de frame incrustado en la captura,
no de un contador del proceso. Capturas:
`traces/screenshots/2026-12-02-mpv-replace-mid.png` (F 177),
`2026-12-02-mpv-final.png`, `2026-12-02-baseline-launch.png`.

## Pump sintético (sin MPV)

`prototypes/kitty-pump/kitty_pump.c` escribe APCs `a=T,f=24` a stdout, con y
sin `i=`, en chunks configurables. Mide el coste del terminal sin decodificar
vídeo.

| Configuración | 360×640 | 720×1280 | 1920×1080 |
|---|---|---|---|
| cola 64 KiB / slice 16 KiB, 4 ms | 4,58 fps (4 KiB), 4,39 fps (64 KiB) | — | — |
| cola 1 MiB / slice 256 KiB, 4 ms | **25,05 fps** (120 frames/4,79 s) | **8,00 fps** | **3,34 fps** |
| + reemplazo anónimo | **27,35 fps** (120/4,39 s) | pendiente | pendiente |

Nota: la cifra de 53,47 fps con budget de 100 ms se obtuvo, pero se descarta
para producto por riesgo de responsividad; 4 ms ya cumple 360p24.

## Trazas

`atrace -a com.termux -c gfx view sched -t N`. Archivos en `traces/`.

Con la build trazada y cola grande:

| Sección | n | total / 10 s | mediana | máx |
|---|---|---|---|---|
| `Terminal.append` | 1739 | 0,915 s (9 %) | 366 µs | 4,6 ms |
| `Kitty.base64` | 8318 | 0,553 s | 34 µs | 3,7 ms |
| `Kitty.finish` | 6603 | 0,160 s | 7 µs | 3,7 ms |
| `Kitty.produce` | 29 | 0,040 s | 1,5 ms | 2,8 ms |
| `traversal` | 362 | 2,518 s | 1,9 ms | 717 ms |

El parseo dejó de ser el cuello; el renderizado de colocaciones y la espera de
fotograma dominan los picos. Con reemplazo anónimo sólo hay una colocación por
ancla, por lo que el coste de `traversal` se mantiene plano.

## `t=s` archivo (prototipo asíncrono) y desglose

Contadores `TermuxKittyPerf` en el hilo decodificador (media por frame tras
calentamiento):

| Etapa | 720p30 | 1080p30 | 1080p60 |
|---|---|---|---|
| Validación | 0,02–0,14 ms | 0,02–0,06 ms | 0,02 ms |
| Lectura archivo | 0,2–0,6 ms | 0,2–0,5 ms | 0,17 ms |
| RGB→ARGB | 0,3–0,95 ms | 0,3–0,8 ms | 0,29 ms |
| Bitmap.createBitmap | 0,2–0,6 ms | 0,2–0,5 ms | 0,17 ms |
| Rechazos | 0 | 0 | 0 |

| Perfil | Productor | Procesados | Presentación Canvas |
|---|---|---|---|
| 720p30 | 4,000 s | 120/120 | ~34 fps ✅ |
| 1080p30 | 4,000 s | 120/120 | ~34 fps ✅ |
| 1080p60 | 4,021 s | 240/240 | ~36 fps ❌ |
| 720p60, ring 2 + ack | 4,000 s | 240/240 | ownership OK |

GLES nativo (`prototypes/gles-bench`, Adreno 650):

| Resolución | Formato | Total | FPS |
|---|---|---|---|
| 720p | RGB24 | 1,89 ms | 529 |
| 720p | RGBA | 3,48 ms | 287 |
| 1080p | RGB24 | 3,74 ms | 267 |
| 1080p | RGBA | 3,33 ms | 300 |
| 4K | RGB24 | 14,15 ms | 71 |

## Memoria compartida

`prototypes/shm-bench/shm_bench.c`, productor y consumidor en procesos
separados (`fork`), checksum FNV-1a por frame, timestamp `CLOCK_MONOTONIC`.
40 frames por corrida, 3 corridas; anillo con 3 slots.

| Transporte | 691.200 B | 2.764.800 B | 6.220.800 B |
|---|---|---|---|
| Base64 socket | 90,7 MB/s | 94,2 MB/s | 93,2 MB/s |
| Archivo+mmap | 132,1 MB/s | 132,8 MB/s | 205,3 MB/s |
| memfd+SCM_RIGHTS | 214,0 MB/s | 239,6 MB/s | 222,5 MB/s |
| anillo memfd | 364–448 MB/s | 480–499 MB/s | 502–515 MB/s |
| anillo ASharedMemory | 333–358 MB/s | 470–481 MB/s | 510–511 MB/s |

Latencia p50 del anillo: 2,2–2,6 ms (360p), 8,8 ms (720p), 19,9 ms (1080p).
Backpressure con consumidor a 5 ms/frame: sin corrupción, el productor espera
(`memfdring-slow` en `results/device/shm-results.jsonl`).

## Limitaciones de la medición

- Una corrida por configuración final; las repeticiones 2 y 3 de MPV son
  consistentes (±0,5 s), pero falta un protocolo térmico completo.
- La temperatura no se registró en cada corrida; el dispositivo estaba a
  ~29–32 °C al inicio y no se observó throttling (`Thermal Status: 0`).
- No hay Perfetto binario; se usó `atrace` en texto.
- No se midió GPU con contadores (sin root); sólo tiempos de `traversal` y
  `Drawing`.
- El APK optimizado conserva las secciones `Trace` de investigación; el parche
  de producto las elimina, por lo que el rendimiento de producción debería ser
  igual o algo mejor.
