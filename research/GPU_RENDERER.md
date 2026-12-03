# GPU_RENDERER — medición y decisión

## Resultado final (A4)

El cuello era la **cadencia de invalidación**, no el draw. Un bucle
`Choreographer.postFrameCallback` "último frame gana" en `TerminalView`
(coalesce los posts y hace una `invalidate()` por vsync) sube la presentación:

| Perfil | Frames nuevos (acks) | `traversal` estacionario |
|---|---|---|
| 720p60 | **58,8–60,3 fps** | 59–61 fps |
| 1080p60 | 47,5–54,2 fps | 56–60 fps |

Con acceso exclusivo desaparecieron los stalls de 0 acks (9 corridas limpias):
eran colisión de builders, no el bucle. **No se integra GLES para composición**:
Canvas+vsync cumple 720p60 y presentación de 1080p60.

El déficit de 1080p60 es del **decodificador único**: 16,3 ms/frame
(`read 4,2 + RGB→ARGB 7,2 + Bitmap 4,4 + ack 0,5`). Canvas no es el límite.
Para ≥55 frames únicos a 1080p60 hace falta GLES con subida RGB24 directa
(elimina ARGB/Bitmap) o una conversión NEON/paralela; no se ha integrado.

## Histórico

Canvas en `TerminalView` se quedaba en **~34–36 fps** con 720p60/1080p60, aunque
el decode hiciera 60 fps y `traversal` sólo consumiera ~20 % del tiempo.

Benchmark EGL nativo en el Adreno 650 (`prototypes/gles-bench/gles_upload_bench.c`,
EGL pbuffer + textura + quad + `glFinish`):

| Resolución | Formato | Upload | Draw | Total | FPS |
|---|---|---|---|---|---|
| 1280×720 | RGB24 | 1,09 ms | 0,81 ms | **1,89 ms** | **529** |
| 1280×720 | RGBA | 2,39 ms | 1,09 ms | 3,48 ms | 287 |
| 1920×1080 | RGB24 | 2,19 ms | 1,55 ms | **3,74 ms** | **267** |
| 1920×1080 | RGBA | 1,92 ms | 1,41 ms | 3,33 ms | 300 |
| 3840×2160 | RGB24 | 9,65 ms | 4,49 ms | 14,15 ms | 71 |

Conclusión: GLES tiene margen sobrado para 1080p60 (16,7 ms de presupuesto) y
para 4K60 (16,7 ms; 14,15 ms medido, justo). AHB sólo aporta si se quiere
evitar la subida de CPU en 4K o integrar MediaCodec sin readback.

**Matiz crítico (A4):** el benchmark mide throughput con `glFinish`, no la
cadencia de presentación. `draw` es 4,1 ms y `traversal` 5,8 ms, pero la app
invalida cada ~27 ms. Un overlay GLES alimentado por `postTerminalUpdate`
heredaría esos 36 fps. Antes de GLES hay que probar un bucle
`Choreographer.postFrameCallback` "último frame gana" en Canvas: si llega a 60,
GLES no es necesario.

## Matriz de decisión

| Perfil | Transporte | Render | ¿Por qué? |
|---|---|---|---|
| 360p24 | Base64/PTY + parche | Canvas | ya cumple; mínimo cambio |
| 720p30 | `t=s` archivo + ring | Canvas | decode 60 fps; Canvas 34 > 30 |
| 1080p30 | `t=s` archivo + ring | Canvas | decode 60 fps; Canvas 34 > 30 |
| 720p60 | `t=s` + ring + ack | **Canvas + vsync** | ✅ 58,8–60,3 fps |
| 1080p60 | `t=s` + ring + ack | Canvas + vsync (presentación) | ⚠️ 47–54 frames nuevos; GLES para ≥55 únicos |
| 4K60 | `t=s` + AHB/GLES | **GLES/AHB** | 14,15 ms; poco margen |

## Diseño GLES recomendado

- `SurfaceView`/`GLSurfaceView` dedicado, hilo de render propio.
- Textura persistente `GL_TEXTURE_2D` del tamaño del frame; `glTexSubImage2D`
  por frame con `GL_RGB` + `GL_UNPACK_ALIGNMENT=1` (evita ARGB).
- Quad con shader trivial; `glViewport` y escala al rectángulo de la colocación.
- Composición: texto en Canvas sobre la vista; imagen en la superficie GL
  debajo/encima según `z`. O renderizar todo el terminal en GL (más trabajo).
- Sincronización: `eglCreateSyncKHR`/`eglClientWaitSyncKHR` o doble buffer;
  no bloquear el hilo principal.
- Fallback: si EGL falla, Canvas (30 fps) y aviso.

## AHB / EGLImage

- `AHardwareBuffer_allocate` OK (RGBA_8888).
- Importar con `eglGetNativeClientBufferANDROID` + `eglCreateImageKHR` +
  `glEGLImageTargetTexture2DOES`.
- Útil si el productor ya tiene el frame en AHB (MediaCodec) y se evita el
  `glTexSubImage2D`; no es necesario para 1080p60 con RGB24.
- Probar formatos, stride, usage y fences antes de adoptar.

## Qué no hacer

- No introducir GLES para 360p24/720p30/1080p30: Canvas cumple y es menos
  complejo.
- No declarar zero-copy sin demostrar qué copias desaparecen.
- No reescribir el renderer de texto; mantener Canvas para texto.
- No usar `Bitmap.Config.HARDWARE` para escribir píxeles desde CPU.

## Evidencia

- `traces/2026-12-03-ts720p60-atrace.txt`: traversal ~34 fps.
- `traces/2026-12-03-ts1080p60-atrace.txt`: traversal ~36 fps.
- `prototypes/gles-bench/gles_upload_bench.c` y salidas en
  `results/device/gles-bench.txt`.
