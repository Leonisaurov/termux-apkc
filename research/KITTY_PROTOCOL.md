# KITTY_PROTOCOL — compatibilidad y cambios

## Matriz del motor fijado (`6779459` + parches)

| Elemento | Soporte | Nota |
|---|---|---|
| `a=t` store | ✅ | requiere `i` o `I` |
| `a=T` display | ✅ | sin `i` crea colocación anónima |
| `a=f` frame | ✅ | animación |
| `a=a` animation control | ✅ | |
| `a=c` compose | ✅ | |
| `a=p` placement | ✅ | reubicación por `p` |
| `a=d` delete | ✅ | modos `d` |
| `a=q` query | ✅ | responde por APC |
| `t=d` directo | ✅ | streaming Base64 |
| `t=f` archivo | ✅ | regular, ventana `O`/`S`, 16 MiB |
| `t=t` temporal | ✅ | borra sólo si marcador+tpm |
| `t=s` shared memory | ❌ | `ENOSYS` (no hay `shm_open`) |
| `f=24` RGB | ✅ | |
| `f=32` RGBA | ✅ | |
| `f=100` PNG | ✅ | BitmapFactory |
| `o=z` zlib | ✅ | |
| `q=0/1/2` | ✅ | 2 suprime todo |
| `m=0/1` chunks | ✅ | |
| `U=0/1` placeholder | ✅ | |
| `i`, `I`, `p`, `z`, `x/y/w/h`, `X/Y`, `c/r`, `C`, `S/O` | ✅ | |

Límites: 16 MiB transmitidos, 32 MiB decodificados, 2048 B de control, 64
claves, 16 MiB de decodes en vuelo por sesión, 32 MiB de bitmaps de
colocaciones no almacenadas, 256 imágenes/32 MiB de store, 512 frames por
animación.

## Cambio de comportamiento: `a=T` anónimo en el mismo anclaje

**Antes:** cada `a=T` sin `i=` creaba una colocación nueva que poseía su bitmap.
A 360×640×4 = 921.600 B, el presupuesto de 32 MiB se agotaba en 36 frames; el
frame 37 se rechazaba (`EINVAL:image placement failed`) con `q=2`, así que el
cliente no se enteraba y la imagen quedaba congelada.

**Ahora:** si `a=T` no trae `i` (o `I`), se eliminan las colocaciones anónimas
previas **en la misma celda de anclaje** antes de colocar la nueva. Es lo que
necesita un productor de vídeo que reescribe el mismo rectángulo.

Código: `TerminalEmulator.placeKittyGraphics`, rama `else` tras
`imageId != 0`, filtro `imageId == 0 && placementId == command.placementId &&
r == row && p.column == col`.

No afecta a:

- `a=p` (las colocaciones sin id siguen siendo aditivas).
- Imágenes con `i=`.
- Placeholders `U=1`.
- Imágenes anónimas en celdas distintas (coexisten).

Riesgo: un cliente que quiera apilar varias imágenes anónimas en la misma celda
perderá las anteriores. Kitty estándar no garantiza ese caso; el presupuesto
tampoco lo permitía. Documentarlo en release notes.

## Base64 por tabla

Sustituye el acumulador bit a bit por grupos de 4 chars → 3 bytes, con tabla de
128 entradas y cola parcial para el último grupo. `finishStream` valida y emite
el resto (1 o 2 bytes). Reduce `Terminal.append` a ~9 % del hilo principal en
las trazas.

## Orden de capas

No tocar `layerSteps`/`window`: garantizan que un `delete` no adelante a un
decode en vuelo y que una actualización sincronizada (2026) se aplique entera.
El reemplazo anónimo se ejecuta dentro de `placeKittyGraphics`, ya en el paso
de capa, así que conserva el orden.

## Pruebas existentes

`terminal-emulator/src/test/java/com/termux/terminal/KittyGraphicsProtocolTest.java`
cubre respuestas, `t=s` (ENOSYS), límites y orden. Falta:

- Test de reemplazo anónimo: dos `a=T` sin `i` en la misma celda → una sola
  colocación y sin crecimiento de bytes.
- Test del decodificador por tabla: longitudes 0/1/2/3 mod 4, padding, espacios,
  payload inválido, límite 16 MiB.
- Test de cola/slice: 1 MiB de salida, una sesión, sin perder bytes.
- Test de dos sesiones concurrentes con imágenes.

## Compatibilidad con `t=s`

Responder `ENOSYS` es correcto mientras no exista un receptor seguro. No
“fingir” soporte aceptando el nombre y devolviendo una imagen vacía.
