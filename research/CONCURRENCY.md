# CONCURRENCY — hilos, colas y bloqueos

## Arquitectura actual

- **Hilo lector** (`TermSessionInputReader`): `read()` del PTY en bloques de
  64 KiB → `ByteQueue.write` (bloquea si está llena) → `onProcessOutputQueued`.
- **Hilo principal**: `MSG_NEW_INPUT` → `drainProcessOutputTurn` (presupuesto
  `DRAIN_BUDGET_NANOS = 4 ms`) → `mEmulator.append` → `notifyScreenUpdate`.
- **Hilo escritor** (`TermSessionOutputWriter`): cola de entrada → `write` al PTY.
- **Decodificador** `TermuxKittyPngDecoder`: executor estático de un hilo para
  PNG/raw/frame/compose. La colocación se publica con `postTerminalUpdate` al
  hilo principal.
- **RenderThread**: dibuja las colocaciones y el texto; el hilo principal
  graba comandos y espera con `postAndWait`.

## Cuello identificado y corregido

Con `PROCESS_OUTPUT_QUEUE_BYTES=64 KiB` y `DRAIN_SLICE_BYTES=16 KiB`, cada
frame de 921 KiB requiere ~58 handoffs lector→hilo principal. El coste de
despertar/procesar cada slice limitaba el consumo a ~4 MB/s (≈4,5 fps en
360p24). Subir a **1 MiB de cola** y **256 KiB de slice** reduce a ~4 handoffs
por frame y sube a **25–27 fps**. El presupuesto de 4 ms se mantiene para no
sacrificar responsividad; con 100 ms se llegó a 53 fps, pero se descarta.

## Modo de fallo: deadlock bidireccional del PTY

Reproducido al ejecutar MPV con `--input-terminal=no` (y en una sesión
contaminada): el cliente no lee las respuestas del terminal; el buffer de
entrada del PTY se llena; el hilo escritor del terminal se bloquea; un hilo que
escribe en la sesión (p. ej. una respuesta Kitty) bloquea el hilo principal;
el lector deja de drenar la salida; MPV se bloquea escribiendo vídeo. Ambos
procesos a 0 % CPU, imagen congelada.

Mitigaciones recomendadas:

1. **Nunca bloquear el hilo principal en `TerminalSession.write`.** Usar una
   cola de salida acotada y descartar/responder error si está llena, en vez de
   esperar al hilo escritor.
2. Tiempo máximo de espera en `mWriteLock` (p. ej. 100 ms) y log.
3. No escribir respuestas Kitty no solicitadas con `q=2`.
4. Detectar cliente que no lee: si la cola de salida lleva N ms llena, marcar
   sesión “no interactiva” y dejar de responder.
5. En el arnés, no usar `--input-terminal=no` con `vo=kitty`; dejar que MPV
   drene stdin.

No reproducir este deadlock en producción. El terminal no debe cerrarse ni
corromperse; la sesión debe poder recuperarse con Ctrl+C o cerrando el panel.

## Decodificador

- Executor único global: serializa sesiones y animaciones. Un PNG grande
  bloquea a los demás.
- `decodeBytesInFlight` es por sesión (16 MiB), no global; varias sesiones
  pueden superar el límite agregado.
- Cola sin límite; la admisión sólo cuenta bytes en vuelo.
- Recomendación: presupuesto global + scheduler justo por sesión, reserva antes
  de encolar y liberación en todos los caminos (éxito, error, cancelación).
  No bloquear el hilo de terminal; responder `ENOSPC`.

## Orden

`layerSteps`/`window` preservan el orden de las capas. El reemplazo anónimo se
hace dentro de `placeKittyGraphics`, ya en el paso ordenado; no introduce una
nueva carrera. No moverlo al parser sin un mecanismo de orden equivalente.

## Qué NO hacer

- No crear un hilo por frame.
- No mover el estado del emulador a varios hilos sin un modelo de propiedad.
- No usar colas ilimitadas.
- No hacer `join()` del decoder desde el hilo principal.
- No incrementar el budget a 100 ms en producción sin medir jank de UI.

## Ownership de `t=s`

El ring de archivos usa un `seq` por frame y un ack mapeado por slot. El
productor no reutiliza un slot hasta que el terminal confirma que creó el
Bitmap. Con ring 2 y 720p60 se completaron 240/240 frames en 4,000 s; con
consumidor lento el productor se bloquea (backpressure) en vez de pisar el
frame. Falta extenderlo a fences de GPU y a varias sesiones.

## Siguiente paso experimental

Un **hilo parser propietario** del `TerminalEmulator`, con el hilo principal
consumiendo snapshots inmutables para dibujar. Elimina el handoff y permite
parsear a ~36 MB/s sin depender del frame clock. Requiere:

- cola de entrada SPSC,
- snapshot por frame (o doble buffer de filas),
- publicar un único `invalidate` por frame,
- sincronización de selección/entrada,
- tests de carreras y de orden de capas.

Es la vía para 720p/1080p sobre Base64, aunque la memoria compartida sigue
siendo mejor para el transporte.
