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
| C2 | Crítico (aprobado con condiciones) | Overlay encima para `z>=0` es correcto, pero debe usar `TextureView` (no `SurfaceView` hermano), clip por rectángulo de celdas, seguir slide de teclado/drag de paneles, y enrutar sólo frames de vídeo; `z<0`/Sixel/placeholder por Canvas | `KittyLayerPainter.java:95-110,135-137`; `TerminalView.java:131-147` | 5 tests de composición/gesto/rotación; ack tras presentar |
| C3 | Crítico | Ack tras `Bitmap.createBitmap`, no tras presentación; lectura fallida deja al productor bloqueado sin error/timeout | `KittyGraphicsProtocol.java:529-535,823-839` | `onFramePresented(seq)` desde el renderer; ack de error `UINT64_MAX` o timeout en el productor |
| A1 | Alto | `decodeBytesInFlight` cobra `expected/8`: 16 MiB permiten ~128 MiB en vuelo | `KittyGraphicsProtocol.java:513` | Cobrar `pixelBytes` o separar presupuesto de frames del de PTY; medir 1080p60 |
| A2 | Alto | `.ack` se abre con `RandomAccessFile("rw")`, sigue symlinks | `KittyGraphicsProtocol.java:529-534` | `Os.open(O_WRONLY\|O_NOFOLLOW)`, `fstat` regular/uid/mode |
| A3 | **DESCARTADO** | AHB→`Bitmap.wrapHardwareBuffer` cambia el almacenamiento/upload, no dispara `invalidate()`; el cuello es la cadencia | `draw` 4,1 ms < 16,7 ms; `traversal` 5,8 ms | No adoptar AHB para cadencia |
| A4 | **ABIERTO** | Un overlay GLES alimentado por `postTerminalUpdate` heredaría los ~36 fps; el benchmark EGL mide throughput con `glFinish`, no presentación | `GPU_RENDERER.md:9-10`; `CONCURRENCY.md:11-14` | Probar primero un bucle `Choreographer.postFrameCallback` "último frame gana" en Canvas; si ≥55 fps, no hace falta GLES |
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

## Reevaluación A4/C2 (2026-12-03)

- **A3 descartado**: AHB no cambia la cadencia de `invalidate()`.
- **A4 abierto**: probar bucle vsync "último frame gana" en Canvas antes de GLES.
  Si Canvas llega a 60, la mejor opción es no integrar GLES.
- **C2 aprobado con condiciones**: overlay `z>=0` con `TextureView`, clip de
  celdas, transformaciones de teclado/paneles, y `z<0`/placeholder por Canvas.

## Estado de resolución (modo B, 2026-12-03)

| ID | Estado | Evidencia |
|---|---|---|
| C1 | ✅ confirmado | `TsSecureFile` `O_NOFOLLOW`/`fstat`/`pread`; adversarias symlink/FIFO/truncado |
| C2 | ✅ confirmado (sin GLES) | Se descartó el overlay; Canvas+vsync; capturas keyboard/selection/paneles/rotación |
| C3 | ✅ confirmado con matiz | Ack de presentación en `KittyLayerPainter:143`; superseded/coalesced ack es de flujo, documentado |
| A1 | ✅ confirmado | `MAX_DECODED_BYTES=32 MiB` como presupuesto de frames; 1080p30 120/120 |
| A2 | ✅ confirmado | `.ack` con `O_NOFOLLOW`/`fstat`; symlink rechazado |
| A3 | ✅ descartado | AHB no cambia la cadencia de invalidación |
| A4 | ✅ confirmado | Bucle vsync; 720p60 57,9 fps; 1080p60 presentación 55–60 |
| M1 | ✅ confirmado | Teclado/selección/paneles/rotación con vídeo; sin FATAL/SIGBUS |
| M2 | ✅ cerrado | QA `BUILD SUCCESSFUL`; `streamBatch[4096]`→4095 en tests **y** producción (`a7c9e69`), re-verificado sin AIOOBE |

## Modo B — veredicto final

**APROBAR** el cierre (2026-12-03): M2 cerrado, A1/32 MiB confirmado, ack de
presentación cableado, SHA instalado coincide, fix 4095 en producción y
capturas/interacción sin regresión visible. Única deuda declarada: 1080p60
únicos 40,8–46,8 por el decodificador (presentación 54–60), no bloqueante.

## Modo B — veredicto inicial y cierre

El `critico` rechazó el cierre por **evidencia faltante**, no por un defecto de
código confirmado: M2, presupuesto A1, cableado de `onFramePresented`, capturas
y SHA instalado. Tras verificar:

- SHA instalado = APK construido.
- `onFramePresented` está en `KittyLayerPainter:143`.
- Presupuesto de frames = 32 MiB; lectura por frame ≤16 MiB.
- Capturas 360p24/720p60/1080p60 sin derrame; interacción y adversarias verdes.
- Sin GLES/async/Perf en el DEX.

Queda **M2** y el contrato de ack de flujo vs presentación. Si M2 no se puede
ejecutar en APKC, se documenta el bloqueo y no se marca ✅.

## Reevaluación A4/C2 (2026-12-03)

- **A3 descartado**: AHB no cambia la cadencia de `invalidate()`.
- **A4 abierto**: probar bucle vsync "último frame gana" en Canvas antes de GLES.
  Si Canvas llega a 60, la mejor opción es no integrar GLES.
- **C2 aprobado con condiciones**: overlay `z>=0` con `TextureView`, clip de
  celdas, transformaciones de teclado/paneles, y `z<0`/placeholder por Canvas.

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
