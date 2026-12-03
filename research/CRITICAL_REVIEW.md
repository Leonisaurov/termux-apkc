# CRITICAL_REVIEW — auditoría del plan de implementación

Fecha: 2026-12-03. Auditor: `critico` (modo A). Artefacto atacado:
`IMPLEMENTATION_PLAN.md`, `GPU_RENDERER.md`, `ARCHITECTURE.md`,
`CONCURRENCY.md`, `POSIX_SHM.md`, `patches/ts-file-async-prototype.patch` y
`src/com/termux/terminal/KittyGraphicsProtocol.java`.

Veredicto inicial: **RECHAZAR tal cual; APROBAR CON CONDICIONES** tras resolver
C1/C2/C3, el presupuesto A1, los symlinks A2 y los tests M2.

## Hallazgos

| ID | Sev | Hallazgo | Evidencia | Resolución |
|---|---|---|---|---|
| C1 | Crítico | `t=s` valida con `File.getCanonicalFile/isFile/length` en el hilo de terminal y abre con `RandomAccessFile` en el worker: TOCTOU, symlink, FIFO, sin `fstat` uid/mode | `KittyGraphicsProtocol.java:497-517` | `Os.open(O_RDONLY\|O_CLOEXEC\|O_NOFOLLOW)` + `Os.fstat` + `pread` **en el worker**; tamaño sobre el fd. Si no hay `O_NOFOLLOW`, rechazar `t=s` |
| C2 | Crítico | Un único overlay GLES no puede estar debajo (`z<0`) y encima (`z>=0`) del texto; los fills opacos del `TerminalView` tapan una superficie detrás | `KittyLayerPainter.java:29-31,80`; `TerminalRenderer.java:996-1004`; `TerminalView.java:69` | Overlay **encima** sólo para `z>=0` (caso vídeo), `z<0`/placeholder por Canvas; prototipo con capturas; probar toolbar/teclado/clip/rotación |
| C3 | Crítico | Ack tras `Bitmap.createBitmap`, no tras presentación; lectura fallida deja al productor bloqueado sin error/timeout | `KittyGraphicsProtocol.java:529-535,823-839` | `onFramePresented(seq)` desde el renderer; ack de error `UINT64_MAX` o timeout en el productor |
| A1 | Alto | `decodeBytesInFlight` cobra `expected/8`: 16 MiB permiten ~128 MiB en vuelo | `KittyGraphicsProtocol.java:513` | Cobrar `pixelBytes` o separar presupuesto de frames del de PTY; medir 1080p60 |
| A2 | Alto | `.ack` se abre con `RandomAccessFile("rw")`, sigue symlinks | `KittyGraphicsProtocol.java:529-534` | `Os.open(O_WRONLY\|O_NOFOLLOW)`, `fstat` regular/uid/mode |
| A3 | Alto (incierto) | La decisión Canvas≤30/GLES≥60 no probó AHB→`Bitmap.wrapHardwareBuffer`→Canvas | `GPU_RENDERER.md:5-7` | Reevaluar con datos: `draw` 4,1 ms < 16,7 ms; el límite es la frecuencia de invalidación, no el upload. Si AHB no cambia la invalidación, cerrar A3 |
| M1 | Medio | Rotación/background/paneles y ciclo de vida de EGL no probados; `TerminalView` es `final` | `TerminalView.java:69`; `ACCEPTANCE_CRITERIA.md:33` | Test rotación/background/2 paneles; recrear textura en `surfaceCreated/Changed` |
| M2 | Medio | Faltan tests JVM de Base64, reemplazo anónimo, cola/slice y rutas inválidas | `KITTY_PROTOCOL.md:78-83` | Añadirlos y ejecutarlos antes de Fase B |

## Pre-mortem

Fase D “terminada” con un `GLSurfaceView` **debajo** del `TerminalView`: el
texto se ve, el vídeo no, porque los fills de celda son opacos; el benchmark
GLES sigue en verde y la métrica de fps no detecta la regresión visual. Por eso
C2 exige captura con `z<0`, `z>=0` y placeholder, no sólo fps.

## Condiciones de aprobación

1. C1/A2 resueltos con `O_NOFOLLOW`/`fstat`/`pread` y pruebas de symlink/FIFO.
2. C2 resuelto con un prototipo de composición y capturas; `z<0`/placeholder por
   Canvas; toolbar/teclado/clip/rotación probados.
3. C3 resuelto con ack de presentación o timeout/neg-ack.
4. A1 corregido y 1080p60 medido con el presupuesto real.
5. M2 tests verdes.
6. A3 cerrado con una medición o un argumento basado en `draw`/`traversal`.

## Estado de resolución

| ID | Estado | Responsable |
|---|---|---|
| C1 | en curso | builder seguridad (`feat/ts-security`) |
| C2 | en curso | builder GLES (`feat/gles-renderer`) |
| C3 | en curso | builder seguridad + GLES |
| A1 | en curso | builder seguridad |
| A2 | en curso | builder seguridad |
| A3 | reevaluación | critico |
| M1 | pendiente | builder GLES |
| M2 | en curso | builder seguridad |
