# SIXEL_ITERM2 — auditoría y plan

## Sixel

### Implementación

`terminal-emulator/.../TerminalSixel.java` + parche
`patches/sixel-batched-pixels.patch` (aplicado al `src/` generado).

- Bitmap ARGB_8888 con holgura de 100 px al crecer (`resizeBitmap`).
- `readData` procesa `$` (fin de banda, `mCurX=0`), `-` (nueva banda,
  `mCurY+=6`) y datos `?`–`~`.
- El parche acumula una banda de 6 filas en `int[] mBandPixels` y hace
  `Bitmap.setPixels` una vez por banda.
- `getBitmap()` hace `flushBand()`.
- `resize()` sólo crece (`Math.max`).

### Sospecha de resize/bandas

Revisión: `flushBand()` escribe `mBandWidth` píxeles con `mBandStride` en
`(0, mCurY)`. Si `resize()` sustituye el bitmap, el nuevo es ≥ el anterior y
`resizeBitmap` conserva píxeles; la banda pendiente se escribe después. No se
observa un fallo de stride en lectura. **No confirmado**; hace falta una prueba
en dispositivo.

### Prueba pendiente

```sh
mpv --no-config --vo=sixel --frames=30 --vo-sixel-width=360 --vo-sixel-height=640 clip.mp4
```

Capturar antes/después. Revisar:

- cursor y modo alternativo (`--vo-sixel-alt-screen`);
- restauración al salir;
- bandas de color (`$`) y nueva línea (`-`);
- datos incompletos/`ESC \\`;
- transparencia;
- resize durante la reproducción.

Si la corrupción es de estado (cursor/alt-screen), el arreglo es de
`TerminalEmulator`, no del bitmap. Si es de píxeles, revisar
`flushBand`/`resize` y añadir un test de bandas tras resize.

## iTerm2

`ITermImage.java`: OSC 1337, singlepart y multipart, límite 16 MiB.
El parche `graphics-overhead.patch` evita `substring` en la acumulación.

Pendiente:

- imagen multipart grande;
- cancelación a mitad;
- restauración de cursor;
- transparencia;
- límites y errores.

## Convergencia

Kitty, Sixel e iTerm2 pueden compartir:

- `KittyImageStore`/presupuesto de bytes (con cuidado: Sixel no tiene ids);
- pool de bitmaps reutilizables;
- renderer de imagen (Canvas/GLES);
- instrumentación (`Terminal.render`, `Kitty.produce`).

No compartir el parser: los protocolos son distintos. Mantener parsers
independientes y una capa común de “imagen + colocación”.

## Reproducción en dispositivo (2026-12-02)

Comando:

```sh
mpv --no-config --vo=sixel --vo-sixel-alt-screen=no     --vo-sixel-width=360 --vo-sixel-height=640 --frames=10 f360p24.mp4
```

Resultado: `rc=134` (SIGABRT) en 0,558 s. El terminal **no** quedó corrupto: el
prompt y el teclado siguieron operativos (captura
`traces/screenshots/2026-12-02-sixel.png`).

Log (`results/device/mpv-sixel.err`):

```
../src/video/out/vo_sixel.c:464: SIXELSTATUS slice_dither(struct slice *):
assertion "sixel_dither_get_num_of_palette_colors(s->dither) == ncolors" failed
```

Conclusión: este fallo es del **productor MPV/libsixel**, no del parser Sixel
del terminal. No se puede atribuir la corrupción original a este caso sin una
prueba con otro productor. Repetir con `chafa`/`timg` y con
`--vo-sixel-dither` distinto.

## Prueba con chafa (Sixel e iTerm2)

```sh
chafa --format sixel --size 40x20 /sdcard/Download/test.png
chafa --format iterm  --size 40x20 /sdcard/Download/test.png
```

- **Sixel:** `rc=0`; la imagen se renderiza con colores correctos y el terminal
  restaura el prompt (captura `2026-12-02-chafa-sixel.png`). El parser Sixel y
  el parche por bandas funcionan para este caso.
- **iTerm2 con chafa:** `rc=0` pero **no se ve imagen**. El payload capturado
  (`results/device/iterm.bin`) es **TIFF** (`SUkq...`), y Android
  `BitmapFactory` no decodifica TIFF. No es un fallo del parser.
- **iTerm2 con PNG:** un `OSC 1337;File=inline=1:...` con Base64 de un PNG
  **sí se renderiza** (captura `2026-12-02-iterm-png-clean.png`). El receptor
  funciona para PNG/JPEG/GIF; falta degradar o rechazar TIFF con un mensaje
  claro.

## Estado

- Sixel: ✅ funciona con chafa; MPV aborta por una aserción de libsixel (no es
  el terminal). Falta la corrupción original con otro clip/opciones.
- iTerm2: ❌ `chafa --format iterm` no muestra imagen; investigar el payload.
- No se declara corregida la corrupción Sixel sin captura antes/después del
  caso original.
