# STATUS — Termux Graphics Next Generation

Actualizado: 2026-12-02 (fase 3: objetivo 360p24 cumplido).

## Resumen

| Área | Estado | Evidencia |
|---|---|---|
| Espacio de investigación | ✅ | este directorio |
| Perfil del dispositivo | ✅ | `handoff/DEVICE_PROFILE.md` |
| Sonda IPC/memoria | ✅ | `results/device/ipc-probe.txt` |
| Línea base APKC | ✅ | `builds/baseline-build.log`; APK 146,9 MB |
| APK debug | ✅ | `builds/debug-build.log` |
| Reproducción del fallo | ✅ | 360 frames / 76,15 s; frame 35 |
| Diagnóstico cola/slice | ✅ | 4,5 → 25,05 fps |
| Diagnóstico presupuesto 32 MiB | ✅ | 36 × 921.600 B = frame 35 |
| Parche de producto | ✅ | `patches/kitty-transport-optimizations.patch` |
| **360p24 real** | ✅ | **24,45 fps; 15,225 s; F 177 a 7,4 s** |
| 720p30 | ✅ | `t=s` + ring: 120/120; Canvas 34 fps |
| 1080p30 | ✅ | `t=s` + ring: 120/120; Canvas 34 fps |
| Bench SHM nativo | ✅ | ring 364–515 MB/s |
| `t=s` archivo asíncrono + ring | ⚠️ | renderiza 720p/1080p; ~15 fps a 720p; falta GPU/pool para 30 |
| Sixel en dispositivo | ✅ | chafa OK; MPV aborta en libsixel |
| GPU/AHB | ✅/⚠️ | benchmark 720p 529, 1080p 267, 4K 71; GLES no integrado |
| Handoff | ✅ | 23 documentos |
| Proyecto definitivo | ✅ | `feat/graphics-final` mergeado a `main` (`c77e78b`); APK final |
| Prompt segundo agente | ⏳ | en preparación |

## Hechos clave

1. `mpv.conf` trae `vid=no`: `mpv --vo=kitty` sólo audio. No es Kitty.
2. Bionic no tiene `shm_open`; `t=s` responde `ENOSYS` correctamente.
3. El terminal consumía ~4 MB/s por la cola de 64 KiB/slices de 16 KiB.
   Con 1 MiB/256 KiB sube a ~25 fps a 360p24.
4. El presupuesto de 32 MiB de colocaciones no almacenadas congelaba el vídeo
   en el frame 36. El reemplazo anónimo en el mismo anclaje lo corrige.
5. El PTY topa en ~21 MB/s; 720p30/1080p30 necesitan SHM.
6. Transporte medido: ring memfd 364–515 MB/s, memfd/frame 214–240,
   archivo 132–205, Base64 socket 91.

## Bloqueos

- Sin root no hay `perf_event_open`/`simpleperf`/`debuggerd` ni contadores GPU.
- `/data` al 98 %; no copiar 4K.
- Deadlock por PTY si el cliente no lee respuestas; mitigación pendiente.

## Siguiente acción

1. Escribir el receptor `t=s` archivo y el parche MPV emparejado.
2. Añadir tests JVM del parche.
3. Preparar el checkout definitivo y el `AGENT_PROMPT.md`.
