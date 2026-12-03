# FINAL_EVIDENCE — cierre de huecos del `critico`

Fecha: 2026-12-03. Artefacto: `feat/graphics-final` @ `116f25c`, APK
`8a21016d542fc2f7f78118c83d2fad5d5485d5ab2de8436dcf8fe2995fa26c77`.

## Verificado con comando

| Punto | Evidencia | Resultado |
|---|---|---|
| SHA instalado | `adb shell pm path com.termux` + `sha256sum /data/app/.../base.apk` | `8a21016d...c77` = APK construido |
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
- Final: 44,6–46,8 en 2 corridas; presentación 55–60.
- No hay A/B con/sin `superseded ack` que atribuya la diferencia; se documenta
  como **incierto** (posible varianza térmica/IO o coste del ack síncrono).
- No se integra GLES: la presentación cumple; los únicos están limitados por el
  decodificador (RGB→ARGB + Bitmap).

## M2 — tests JVM

QA sólo-host ejecutó `./gradlew :terminal-emulator:testDebugUnitTest`:
`BUILD SUCCESSFUL in 22s`. Encontró un bug real: `streamBatch[4096]` no es
divisible por 3 y el decodificador por tabla escribe fuera del array; se
corrigió a 4095 **en el árbol de tests**. El árbol final debe aplicar el mismo
fix y re-verificar; no aprobar release sin él. Ver `M2_TESTS.md`.

## Pendiente real

- Resultado de M2.
- Contrato de ack de flujo vs presentación (documentar en `KITTY_PROTOCOL.md`).
- A/B de 1080p60 si se quiere atribuir la caída.
- Merge de `feat/graphics-final` a `main` y actualización del checkout final.
