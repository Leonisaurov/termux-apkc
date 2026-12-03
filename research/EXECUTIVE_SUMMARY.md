# Executive Summary — Termux Graphics Next Generation

Fecha: 2026-12-03. Dispositivo: Samsung SM-G781U (`RFCNB036HWV`), Android 13
(API 33), arm64-v8a, Snapdragon 865, Adreno 650, 5.5 GB RAM, 1080×2400 @120 Hz.
Sin root. APK compilada con APKC.

## Resultado

| Perfil | Transporte | Decode/colocación | Presentación | Veredicto |
|---|---|---|---|---|
| 360×640@24 | Base64/PTY (parche) | — | Canvas | ✅ 24,45 fps; 15,225 s para 15 s |
| 720×1280@30 | `t=s` archivo + ring | 120/120 frames en 4 s | Canvas ~34 fps | ✅ |
| 1920×1080@30 | `t=s` archivo + ring | 120/120 en 4 s | Canvas ~34 fps | ✅ |
| 720×1280@60 | `t=s` + ring + ack | 240/240 en 4 s | Canvas+vsync **57,9 fps** acks; `traversal` 56–59 | ✅ |
| 1920×1080@60 | `t=s` + ring + ack | 215–218/240 | Canvas+vsync presentación 55–60; únicos **44,6–46,8** | ⚠️ GLES para ≥55 únicos |
| 3840×2160 | `t=s` archivo | — | GLES 70 fps upload+draw | ⚠️ experimental |

**Conclusión:** el cuello era la **cadencia de invalidación**, no el render. El
bucle vsync en Canvas lleva 720p60 a 60 fps reales y 1080p60 a 56–60 fps de
presentación. No se integra GLES para composición. A 1080p60 los frames únicos
quedan en 47–54 fps por el decodificador (16,3 ms/frame: RGB→ARGB + Bitmap);
para ≥55 únicos hace falta GLES RGB24 directo o conversión NEON/paralela.

## Desglose por etapa (720p/1080p, `t=s` asíncrono)

Contadores `TermuxKittyPerf` en el hilo decodificador, tras calentamiento:

| Etapa | 720p30 | 1080p30 | 1080p60 |
|---|---|---|---|
| Validación de ruta | 0,14–0,02 ms | 0,06–0,02 ms | 0,02 ms |
| Lectura del archivo | 0,6–0,2 ms | 0,5–0,2 ms | 0,17 ms |
| RGB→ARGB | 0,95–0,29 ms | 0,8–0,3 ms | 0,29 ms |
| `Bitmap.createBitmap` | 0,6–0,2 ms | 0,5–0,2 ms | 0,17 ms |
| Rechazos de admisión | 0 | 0 | 0 |
| **Total por frame** | **~2,3 ms** | **~1,9 ms** | **~0,65 ms** |

`Kitty.produce` total en 1080p60: 1,70 s para 172 frames (9,9 ms de media con
picos de 202 ms por GC/asignación). La media caliente es <1 ms.

## Por qué Canvas no llega a 60

Con 720p60 y 1080p60, `traversal` se queda en ~34–36 fps aunque el decode haga
60 y `traversal` sólo consuma 20 % del tiempo. El límite es el pipeline de
invalidación/draw de `TerminalView` (Canvas), no la CPU ni la GPU.

Benchmark EGL nativo (`prototypes/gles-bench`, Adreno 650):

| Resolución | Formato | Upload | Draw | Total | FPS |
|---|---|---|---|---|---|
| 1280×720 | RGB24 | 1,09 ms | 0,81 ms | 1,89 ms | 529 |
| 1280×720 | RGBA | 2,39 ms | 1,09 ms | 3,48 ms | 287 |
| 1920×1080 | RGB24 | 2,19 ms | 1,55 ms | 3,74 ms | 267 |
| 1920×1080 | RGBA | 1,92 ms | 1,41 ms | 3,33 ms | 300 |
| 3840×2160 | RGB24 | 9,65 ms | 4,49 ms | 14,15 ms | 71 |

GLES con textura reutilizable tiene margen para 1080p60 y 4K60; AHB sólo sería
necesario para evitar la subida de CPU en 4K o para MediaCodec zero-copy.

## Causas raíz del problema original

1. **Configuración:** `mpv.conf` de Termux trae `vid=no`; `mpv --vo=kitty`
   sólo audio. No es Kitty.
2. **Transporte:** Base64/PTY con cola de 64 KiB/slices de 16 KiB limitaba a
   ~4,5 fps; con 1 MiB/256 KiB sube a 25 fps a 360p24.
3. **Presupuesto de 32 MiB:** 360×640×4 = 921.600 B/frame → 36 frames; MPV sin
   `i=` congelaba la imagen en el frame 35. El reemplazo anónimo lo corrige.
4. **Base64 bit a bit:** sustituido por tabla; `Terminal.append` cae a ~9 %.

## Transporte medido

| Transporte | Throughput | Latencia p50 (360p/1080p) |
|---|---|---|
| Base64 socket | ~91 MB/s | 5,4 / 62,8 ms |
| Archivo + mmap | 132–205 MB/s | 4,0 / 20,7 ms |
| memfd + SCM_RIGHTS | 214–240 MB/s | 2,6 / 23,4 ms |
| Anillo memfd | 364–515 MB/s | 2,2 / 19,9 ms |
| Anillo ASharedMemory | 333–511 MB/s | 2,2 / 19,9 ms |

`shm_open` no existe en Bionic; SysV no; `memfd`+sellos, `SCM_RIGHTS`,
`ASharedMemory` y `AHardwareBuffer` sí.

## Arquitectura recomendada

1. **360p24:** parche Base64/PTY + Canvas. Ya funciona y es el menor cambio.
2. **720p30/1080p30:** `t=s` archivo asíncrono + ring + Canvas. Medido.
3. **720p60/1080p60/4K:** `t=s` + renderer GLES dedicado (textura reutilizable,
   RGB24, `glTexSubImage2D`); Canvas no llega.
4. **AHB/MediaCodec:** opcional; sólo si se busca zero-copy o 4K60 sostenido.
5. **No** sustituir Termux ni integrar Ghostty. No usar `libandroid-shmem` como
   POSIX SHM.

## Entregables

- `handoff/` — 23 documentos con hechos, medidas, riesgos y plan.
- `patches/kitty-transport-optimizations.patch` — 360p24 de producción.
- `patches/ts-file-async-prototype.patch` — `t=s` archivo asíncrono.
- `prototypes/` — sonda IPC, `kitty_pump` con ring, `shm_bench`, `gles_bench`.
- `results/` y `traces/` — datos crudos y capturas del oráculo.
- `~/Develop/Android/termux-apkc/research/` — proyecto y prompt del segundo agente.
- Rama final: `feat/graphics-final` en `~/Develop/Android/termux-apkc-integration`;
  APK `app-graphics-final-2026-12-03.apk` (SHA-256
  `8a21016d542fc2f7f78118c83d2fad5d5485d5ab2de8436dcf8fe2995fa26c77`).

## Incertidumbres

- 720p60/1080p60 con GLES integrado en `TerminalView` no se ha construido; el
  benchmark EGL prueba la capacidad de la GPU, no la composición con texto.
- `t=s` no tiene ack de consumo ni doble buffer con fences; el ring de 8
  archivos funciona en las pruebas, pero falta el ownership de producción.
- Sixel: `chafa` funciona; `mpv --vo=sixel` aborta en libsixel, no en el parser.
- iTerm2: PNG funciona; chafa envía TIFF y Android no lo decodifica.
- Repeticiones térmicas completas y multi-sesión siguen pendientes.
