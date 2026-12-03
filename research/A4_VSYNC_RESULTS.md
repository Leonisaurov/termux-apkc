# Gate A4 limpio — 2026-12-03, dispositivo RFCNB036HWV

Acceso exclusivo al dispositivo y al build. Sin colisión con otro builder.
APK instalado: `feat/gles-renderer` con el bucle de invalidación vsync y `t=s`.

## Build / install

```
APKC_DEPS_HOME=/home/leonisauro/Develop/Research/termux-graphics-research/environment/apkc-deps-patched ANDROID_NDK_HOME=/home/leonisauro/opt/android-sdk/ndk/29.0.14206865 /home/leonisauro/Develop/Research/termux-graphics-research/scripts/build-lock.sh tcr -c 4 -m 5G -r 200M -t 2h sh scripts/build.sh
```
`[apkc] finished in 1m48.505945114s` (gate) y `1m44.315208415s` / `1m48.979875181s`
(builds instrumentados). `adb install -r build/app.apk` → `Success`.

## 720p60 / 1080p60 — 3 repeticiones cada una

Arnés: `research/results/a4-measure-research.sh`; analizador: `a4-analyze.sh`.
Salida literal consolidada en `gate-analysis.txt`. `traversal` = eventos B en
`atrace -t 10 view gfx sched`; `acks` = logs `A4Ack` del receptor `t=s`.
La media de `traversal` incluye calentamiento y cola; la columna
“estacionario” son los buckets de 1 s en el centro de la corrida.

| Caso | productor | acks t=s | acks fps | traversal B | traversal estacionario |
|---|---|---|---|---|---|
| 720p60 r1 | 240/4,000 s = 60,00 | 240/3,980 s | **60,3** | 303 | 59, 59, 60 |
| 720p60 r2 | 240/4,062 s = 59,09 | 240/4,081 s | **58,8** | 302 | 59, 61, 55 |
| 720p60 r3 | 240/4,000 s = 60,00 | 240/3,980 s | **60,3** | 298 | 59, 61, 50 |
| 1080p60 r1 | 240/5,058 s = 47,45 | 240/5,050 s | 47,5 | 375 | 58, 58, 60, 59, 58 |
| 1080p60 r2 | 240/4,509 s = 53,23 | 240/4,510 s | 53,2 | 335 | 56, 60, 56, 59 |
| 1080p60 r3 | 240/4,431 s = 54,88 | 240/4,431 s | 54,2 | 335 | 59, 59, 59, 59 |

**Los stalls con 0 acks desaparecieron**: las 9 corridas limpias (6 de gate +
2 instrumentadas + 1 de desglose) completaron 240/240 frames. El fallo anterior
(0 acks, productor parado en `frame 0`) era colisión de builder, no el bucle
vsync. No se atribuye a otra causa sin evidencia: no hay logs de error en
`a4-r-1080p60-rep2/logcat.txt`, y con acceso exclusivo el mismo arnés funciona.

## Dónde se queda 1080p60

Instrumentación `A4Stage` en el decodificador (`scripts/prepare.py:528+`,
build `gate-parts-1080`): 240 frames, desglose medio por frame a 1920×1080:

```
read_us=4158 conv_us=7178 bmp_us=4443 ack_us=472 total_us=16252
```

El hilo decodificador único tarda ~16,3 ms/frame; el bucle vsync dibuja
`traversal` a 56–60 fps pero no hay frames nuevos para 60 fps. El cuello
restante es `RGB→ARGB` + `Bitmap.createBitmap` (~11,6 ms), no la composición.
Un renderer GLES que subiera RGB24 directamente podría eliminar esa etapa, pero
eso es un cambio distinto (TextureView, clip por celdas, teclado/paneles, ack
tras presentar) y no arregla un productor que no envía.

## 360p24 (MPV real)

```
bash research/results/gate-360.sh
MPV result: mpv-realtime rc=0 ms=15225 / 15246 / 15750 / 16046
Acks: 0   # esperado: ruta Base64/PTY, no t=s
```
Captura `gate-360p24/screenshot-mid.png`: overlay de MPV muestra
`F 192 / 0:00:08` → 24 fps de frame numerado; imagen y texto correctos.
Sin regresión frente a los 24,45 fps de la línea base.

## Teclado, selección, paneles, rotación (con vídeo 720p60)

`bash research/results/gate-interaction.sh` (productor 1200 frames @ 60):

- `keyboard-video.png`: teclado y toolbar visibles, imagen recortada al rectángulo.
- `selection-video.png`: selección de texto con tiradores y menú “Copiar / Más…” sobre el texto, imagen intacta.
- `split-video.png`: dos paneles, vídeo confinado al panel izquierdo, texto en el derecho.
- `split-drag-mid.png` / `split-after-drag.png`: dividir y arrastrar a mitad de gesto respeta la grid; sin derrame.
- `rotation-landscape.png` / `rotation-restored.png`: rotación y vuelta sin crash; `pidof com.termux` = `32465` tras rotar.
- Productor durante la interacción: `frame 1050 17.50s 59.99fps`.

## Veredicto A4

Canvas + bucle vsync sostiene **≥55 fps de presentación** (`traversal`) en
720p60 y 1080p60, y **≥55 fps de frames nuevos en 720p60**. No se integra el
overlay GLES: no hace falta para la composición y evita el riesgo de capas,
teclado y paneles que señaló el crítico.

Matiz obligatorio: en 1080p60 los frames nuevos quedan en 47,5–54,2 fps por el
decodificador (16,3 ms/frame), aunque `traversal` esté a 56–60. Si el criterio
exige ≥55 **frames únicos** también a 1080p, el siguiente paso es GLES alimentado
por este mismo bucle vsync (subida RGB24 directa); el prototipo no integrado está
en `research/prototypes/gles-overlay/`. No se declara 1080p60 cerrado en ese
sentido estricto.

## Estado final del teléfono

Queda instalado el APK de `feat/gles-renderer` (el último build instrumentado,
funcional). Rotación restaurada a vertical. Sin pushes.
