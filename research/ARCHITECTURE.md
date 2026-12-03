# ARCHITECTURE — arquitectura seleccionada

## Principio

Conservar Termux y su emulador. Optimizar la ruta de píxeles por etapas,
midiendo cada una. No sustituir el motor ni integrar Ghostty.

## Ruta actual (después del parche)

```
MPV
 ├─ decode H.264 (CPU, sw)
 ├─ swscale → RGB24
 ├─ Base64 (av_base64_encode)
 ├─ chunks 4096 B → PTY
Termux
 ├─ reader 64 KiB → ByteQueue (1 MiB)
 ├─ main: scan run → Base64 table → 691 KiB
 ├─ finish → toByteArray (copia) → decoder thread
 ├─ rawPixelsToArgb + Bitmap.createBitmap (1 hilo)
 ├─ postTerminalUpdate → placeKittyGraphics
 │    └─ a=T anónimo: reemplaza la colocación de la misma celda
 └─ Canvas: dibuja la colocación (1 bitmap) + texto
```

Medido: 24,45 fps de throughput y ~24 fps visuales a 360p24.

## Ruta objetivo para 720p/1080p

```
MPV
 ├─ decode (CPU o MediaCodec)
 ├─ swscale → RGB24 / YUV
 ├─ escribir frame en archivo privado (mmap) o memfd
 └─ comando pequeño t=s (ruta) o extensión fd → PTY/socket
Termux
 ├─ valida ruta/fd, lee/mmapa SOLO LECTURA
 ├─ rawPixelsToArgb o subida GLES directa
 ├─ textura/bitmap reutilizable (pool)
 └─ composición Canvas (texto) + GPU (imagen)
```

Dos variantes:

1. **Compatible**: `t=s` con archivo privado, receptor endurecido, MPV
   emparejado. Es la ruta de producto a corto plazo.
2. **Máximo rendimiento**: extensión negociada con `memfd`+`SCM_RIGHTS` o
   `AHardwareBuffer`, ack de consumo y ring de 3 slots. No es Kitty estándar.

## Decisiones de diseño

- **No `mmap` de archivos de cliente**: `read()` para evitar SIGBUS; `mmap`
  sólo de buffers propios sellados.
- **Un bitmap/colocación por frame de vídeo**, no acumulación. El reemplazo
  anónimo es la política por defecto para `a=T` sin `i` en la misma celda.
- **Cola/slice grandes** (1 MiB/256 KiB) para reducir handoffs; el budget de
  4 ms mantiene la UI responsiva.
- **Base64 por tabla** en la ruta de streaming; el decodificador queda en 9 %
  del hilo principal.
- **Executor de decode acotado** (pendiente): presupuesto global y scheduler
  justo por sesión.
- **Orden de capas intacto**: `layerSteps`/`window`.
- **Sin cambios silenciosos al protocolo**: `t=s` sigue `ENOSYS` hasta que el
  receptor seguro exista.

## Qué se descartó

- Sustituir Termux por Ghostty/WezTerm: fuera de alcance y rompe funciones.
- `libandroid-shmem` como POSIX SHM: es System V.
- `ASharedMemory` para redimensionar: `ftruncate` da EINVAL.
- Forzar `HAVE_POSIX_SHM`: enlaza símbolos inexistentes.
- Subir el budget a 100 ms: 2× fps pero riesgo de jank.
- `t=s` aceptando nombres POSIX arbitrarios: inseguro e imposible en Bionic.

## Componentes reutilizables

| Componente | Origen | Licencia | Uso |
|---|---|---|---|
| `KittyGraphicsProtocol` | termux-launcher | GPL-3.0 | base del parser |
| `terminal_swapchain` | mpv | LGPL-2.1+ | hilo escritor y ring de texto |
| `vo_kitty` | mpv | LGPL-2.1+ | productor a parchear |
| `LorieBuffer`/AHB | termux-x11 | GPL-3.0 | referencia, no copiar |
| broker memfd | libwrapdroid | BSD-3 | concepto, reimplementar |
| `shmem.c` | libandroid-shmem | BSD-2 | referencia SysV |

## Riesgos

- El reemplazo anónimo cambia semántica para clientes que apilan imágenes sin
  id en la misma celda.
- El parche Base64 debe pasar tests de longitudes/padding.
- El receptor `t=s` es la mayor superficie de seguridad; no implementarlo sin
  las pruebas de `SECURITY.md`.
- El renderizado de imágenes grandes por Canvas puede ser el siguiente cuello;
  medir antes de elegir GLES.
