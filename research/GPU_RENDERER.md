# GPU_RENDERER — estado y plan

## Medido hoy (Canvas)

No se construyeron prototipos GLES/AHB en esta fase. Lo que sí se midió con
`atrace` en la build trazada:

| Sección | Mediana | p95 | Máx |
|---|---|---|---|
| `Terminal.render` | 0,6–1,2 ms | 1,4–1,9 ms | 2,6 ms |
| `traversal` | 1,9–2,5 ms | 4,3–6,3 ms | 380–717 ms |
| `draw` | ~2 ms | ~4,6 ms | 443 ms |
| `postAndWait` | 0,74 s / 10 s | — | 327 ms |

El renderer de texto/colocaciones es barato en mediana; los picos coinciden con
muchas colocaciones acumuladas. Con el reemplazo anónimo sólo queda una
colocación por ancla, por lo que el pico debería desaparecer (pendiente de
repetir la traza con la build final).

## Medido con `t=s` (prototipo asíncrono)

- 720p: ~15 fps efectivos (120 frames enviados a 30 fps; 59 `Kitty.produce` en
  8 s). `traversal` total 0,617 s / 8 s; `Kitty.produce` 0,043 s.
- 1080p: renderiza a 5 fps de prueba; no se validó 30.
- El cuello ya no es el transporte ni la lectura: es el pipeline
  decode/colocación (un decoder, Bitmap.createBitmap + Canvas) y la admisión.

Conclusión provisional: **Canvas no sostiene 720p30/1080p30** con este diseño;
la siguiente ruta es pool de bitmaps + GLES (textura reutilizable, RGB24) o
AHB. Confirmar con una traza de la build final antes de elegir.

## Rutas a comparar (prototipos pendientes)

| Ruta | Qué mide | Riesgo |
|---|---|---|
| A. Canvas actual | línea base | picos con muchas imágenes |
| B. Canvas + bitmap reusable | asignaciones/GC | propiedad del bitmap |
| C. Canvas hardware | ya es hardware en la app | — |
| D. GLES textura reutilizable | subida por frame | contexto/EGL en View |
| E. GLES RGB24 directo | evita ARGB | `GL_UNPACK_ALIGNMENT=1`, `GL_RGB` |
| F. GLES RGBA32 | alineación | más memoria |
| G. AHB + EGLImage | zero-copy | formato/usage/fence |
| H. MediaCodec → AHB | decode GPU | readback si hay composición CPU |

## Hechos del dispositivo

- Adreno 650, GLES 3.2, extensiones `GL_OES_EGL_image`,
  `EGL_ANDROID_get_native_client_buffer`, `EGL_KHR_fence_sync`,
  `GL_EXT_YUV_target`.
- `AHardwareBuffer_allocate` OK (RGBA_8888, usage 0x143).
- `AHardwareBuffer_sendHandleToUnixSocket` OK.
- `eglCreateImageKHR`/`glEGLImageTargetTexture2DOES` no probados aún.

## Plan

1. Repetir `atrace` con la build final (reemplazo anónimo) y confirmar que
   `traversal` ya no tiene picos.
2. Si 360p24 es estable, no introducir GLES: complejidad sin necesidad.
3. Para 720p/1080p, medir primero Canvas con una sola imagen 1280×720/1920×1080
   a 30 fps (pump). Si el renderer no llega, prototipo GLES D/E.
4. GLES: textura persistente, `glTexSubImage2D` con `GL_RGB` y
   `GL_UNPACK_ALIGNMENT=1`; comparar con ARGB.
5. AHB: importar con `eglGetNativeClientBufferANDROID`, crear `EGLImage`,
   `glEGLImageTargetTexture2DOES`, fence `eglCreateSyncKHR` +
   `eglClientWaitSyncKHR`; fallback a subida de textura.
6. No declarar zero-copy sin demostrar qué copias desaparecen.

## Criterio de selección

- 360p24: Canvas actual + reemplazo anónimo (ya cumple).
- 720p30: Canvas si llega; si no, GLES RGB24.
- 1080p30: GLES/AHB; Canvas probablemente no.
- Texto: mantener Canvas; no reescribir el renderer de texto.
