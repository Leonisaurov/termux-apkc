# FINAL_EVIDENCE — cierre de huecos del `critico`

Fecha: 2026-12-03. Artefacto: `feat/graphics-final` @ `4b04a85`, APK
`32c3b80f672af53b9db2e9b07a791a3f20c4b5a36409a94f6694a73cb4237714`.
El APK anterior `8a21016d...` tenía el bug `streamBatch[4096]`; no usar.

## Verificado con comando

| Punto | Evidencia | Resultado |
|---|---|---|
| SHA instalado | `adb shell pm path com.termux` + `sha256sum /data/app/.../base.apk` | `32c3b80f...7714` = APK construido |
| Ack tras presentación | `KittyLayerPainter.java:142-143` | `TsSecureFile.onFramePresented(bitmap)` dentro del draw de Canvas |
| Presupuesto de frames | `KittyGraphicsProtocol.java:516` pasa `MAX_DECODED_BYTES` a `submitDecode`; `:30` = 32 MiB | 1080p30 120/120; presupuesto separado del PTY |
| Límite por lectura | `TsSecureFile.java:131` | `expected` entre 8 B y 16 MiB por frame |
| Sin GLES/async/Perf | `unzip -p build/app.apk classes.dex \| strings \| grep` (critico) | sólo `TermuxTsSecure`; sin `GLES20`/`EGL`/`A4Ack`/`A4Stage`/`Perf` |
| Logs | `TsSecureFile.debug()` tras `Log.isLoggable` | apagados por defecto |
| Captura 360p24 | `final-360p24/screenshot-mid.png` | F 193 / 0:00:08; vídeo + teclado |
| Captura 720p60 | `final-720p60/screenshot-mid.png` | gradiente + barra; texto/teclado intactos |
| Captura 1080p60 | `final-1080p60/screenshot-mid.png` | gradiente + barra; sin derrame sobre UI |
| Interacción | `final-interaction/` | teclado, selección “Copiar/Más…”, paneles con drag, rotación; `pid` vivo, sin FATAL/SIGBUS |
| Adversarias | `final-adversarial/` | symlink×2, FIFO, truncado, fuera de tmp, `.ack` symlink, 2600×2200; sin SIGBUS |

## Ack de frames coalescidos (matiz)

`TsSecureFile` libera un slot con el `seq` del frame anterior cuando llega uno
nuevo (`superseded ack`, commit `24e3930`) y con `seq` de éxito a los 120 ms si
el renderer coalesce (`09c0b37`). Esto es un ack **de flujo**, no una prueba de
presentación; el ack de presentación real sigue en `KittyLayerPainter`. El
productor puede reutilizar el slot antes de que el frame viejo se pinte, pero
el frame nuevo ya está en cola; el contrato debe documentarlo.

## 1080p60: varianza vs regresión

- A4: 47,5–54,2 frames únicos.
- Final: 40,8–46,8 en 3 corridas; presentación 54–60.
- No hay A/B con/sin `superseded ack` que atribuya la diferencia; se documenta
  como **incierto** (posible varianza térmica/IO o coste del ack síncrono).
- No se integra GLES: la presentación cumple; los únicos están limitados por el
  decodificador (RGB→ARGB + Bitmap).

## M2 — tests JVM

QA sólo-host ejecutó `./gradlew :terminal-emulator:testDebugUnitTest`:
`BUILD SUCCESSFUL in 22s`. Encontró un bug real: `streamBatch[4096]` no es
divisible por 3 y el decodificador por tabla escribe fuera del array.
Corregido a 4095 en el árbol de tests **y** en producción
(`graphics-overhead.patch`, `src`), commit `a7c9e69`; re-verificado en
dispositivo: 360p24 15,2–16,0 s, `AIOOBE/FATAL=0`, 720p30 120/120, 720p60
58,2 fps. Ver `M2_TESTS.md`.

## Pendiente real

- M2: ✅ cerrado.
- Contrato de ack de flujo vs presentación: documentar en `KITTY_PROTOCOL.md` (deuda doc).
- A/B de 1080p60 si se quiere atribuir la caída 40,8–46,8 vs 47,5–54,2 (no es gate).
- Merge de `feat/graphics-final` a `main`: ✅ `c77e78b`.
