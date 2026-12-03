# AUDIT — auditoría consolidada del pipeline

## 1. Configuración

- `mpv.conf` con `vid=no` (receta de Termux). Confirmado en el paquete
  instalado (`mpv-probe.out`).
- `--no-config`/`--vid=1` necesario para cualquier prueba de vídeo.
- `--vo-kitty-use-shm=yes` no puede funcionar: no hay `shm_open`.

## 2. Transporte

- MPV: RGB24, Base64, chunks 4096 B, hilo escritor dedicado.
- Terminal: reader 64 KiB → `ByteQueue` (antes 64 KiB, ahora 1 MiB);
  main parse por slices (antes 16 KiB, ahora 256 KiB); budget 4 ms.
- Antes: ~4,7 fps a 360p24. Después: 24–27 fps.
- El PTY + handoff limita a ~21 MB/s; 720p30/1080p30 no son alcanzables.

## 3. Decodificación Base64

- Ruta de streaming: antes acumulador bit a bit; ahora tabla 4→3.
- `dispatchCompleted` copia con `toByteArray()` (se mantiene).
- `Kitty.produce` (raw→ARGB + Bitmap) en hilo aparte: 1,5–2,4 ms/frame.
- Parse en main: 9 % del tiempo tras el cambio.

## 4. Colocaciones y presupuesto

- `placeKittyGraphics` limita bitmaps no almacenados a 32 MiB
  (`MAX_DECODED_BYTES`).
- 360p: 921.600 B/frame → 36 frames. MPV sin `i=` acumulaba y congelaba en 35.
- `KittyImageStore`: 32 MiB/256 imágenes; no desaloja imágenes colocadas.
- `layerSteps`/`window` mantienen el orden; no tocar.
- Corrección: reemplazo anónimo en el mismo anclaje.

## 5. Hilos

- Emulador en hilo principal; reader/writer PTY aparte; decoder único global.
- `decodeBytesInFlight` por sesión.
- Deadlock bidireccional del PTY si el cliente no lee respuestas.
- `TerminalSession.write` bloquea el hilo que escribe si la cola de salida está
  llena.

## 6. Sixel / iTerm2

- Sixel por bandas; sin prueba en dispositivo.
- Sospecha de resize/bandas no confirmada por lectura.
- iTerm2 multipart; sin prueba en dispositivo.

## 7. MPV

- `vo_kitty` no confirma consumo (`q=2`, `terminal_swapchain_wait` sólo espera
  al writer).
- Nombre SHM fijo por VO; sin `memfd` ni `SCM_RIGHTS`.
- `-Dandroid-media-ndk=disabled` en ambas recetas.

## 8. Build

- APKC + apkc-deps requiere el parche de styleables; `build.sh` no lo aplica.
- APK 146 MB, 4 ABIs, firma de prueba.
- Host con poca RAM: usar `tcr -r 200M`.

## 9. Memoria compartida

- `shm_open` ausente; SysV ausente; `memfd` OK; `ASharedMemory` OK sin resize;
  AHB OK; SCM_RIGHTS OK.
- Throughput: ring memfd 364–515 MB/s; archivo 132–205; memfd/frame 214–240;
  Base64 socket 91.

## 10. Conclusión

El problema original tenía tres causas independientes:

1. configuración (`vid=no`),
2. cola/slice pequeños + Base64 bit a bit,
3. presupuesto de 32 MiB + frames anónimos acumulados.

Las tres están identificadas y las dos últimas corregidas y medidas. La
siguiente frontera (720p/1080p) es el transporte: requiere `t=s` archivo o
extensión descriptor, no más microoptimización del parser.
