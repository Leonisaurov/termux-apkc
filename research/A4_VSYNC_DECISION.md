# A4 — bucle de invalidación por vsync y veredicto GLES

Fecha: 2026-12-03. Dispositivo: `RFCNB036HWV` (SM-G781U, Android 13, API 33),
Adreno 650. Sin root. Todo lo que aquí se afirma como medido lleva comando y
salida real; lo que no se pudo medir se marca como **incierto**.

## Hipótesis

`traversal` tarda 5,8 ms y `draw` 4,1 ms por frame a 1080p60, pero el intervalo
era ~27 ms (34–36 fps): el cuello no era el coste de dibujar sino la cadencia de
invalidación, que llegaba a la vista en fases arbitrarias del main thread.

## Cambio

`scripts/prepare.py:556` inyecta en `TerminalView` un `Choreographer.FrameCallback`
(`src/com/termux/view/TerminalView.java:1010-1022`) con una sola bandera
`mPendingVsyncInvalidate`: cada `onScreenUpdated()` (`...:1058`) pide **una**
invalidate en el próximo vsync; los posts que llegan antes se coalescen. Si no
hay `Looper` (tests JVM), cae al `invalidate()` síncrono de siempre. No se tocó
`TerminalSession`, `KittyPlacement`, `layerSteps` ni el orden de capas.

El mismo `prepare.py` aplica de forma reproducible los parches
`kitty-transport-optimizations.patch` y `ts-file-async-prototype.patch`
(`scripts/prepare.py:1279-1280`), añade sus imports (`...:528`) y un log de
diagnóstico `A4Ack` (`...:544`) escrito justo después del `writeLong(seq)` del
ack de `t=s`. Ese log permite distinguir “productor bloqueado” de “pantalla
lenta”. Es un build de investigación, no de release.

## Build e instalación ( ejecutados )

```
APKC_DEPS_HOME=/home/leonisauro/Develop/Research/termux-graphics-research/environment/apkc-deps-patched ANDROID_NDK_HOME=/home/leonisauro/opt/android-sdk/ndk/29.0.14206865 /home/leonisauro/Develop/Research/termux-graphics-research/scripts/build-lock.sh tcr -c 4 -m 5G -r 200M -t 2h sh scripts/build.sh
```
Salida final: `[apkc] finished in 1m45.936599845s`, sin errores de javac.
(La primera pasada falló por los imports de `AtomicLong`/`Log` del parche t=s;
se corrigió en `patch_ts_imports` y la segunda pasada compiló limpio.)
```
/home/leonisauro/Develop/Research/termux-graphics-research/scripts/device-lock.sh sh -c 'adb install -r .../build/app.apk && bash .../a4-measure-research.sh 1280 720 240 60 a4-r-720p60-diag'
```
Salida: `Success`; `A4 tracer events: 319`; productor `done frames=240 seconds=4.000 fps=60.00`;
`grep -c A4Ack ... = 240`.

## Medición

Arnés: `research/results/a4-measure-research.sh` (empuja
`device-ts-ack.sh`, fuerza stop, arranca Termux, entra en `bash` porque fish
se come el payload APC, traza `atrace -b 32768 -t 10 view gfx sched`, cuenta
eventos `traversal` B y acks `A4Ack`). Analizador:
`research/results/a4-analyze.sh`.

| Caso | acks t=s | traversal B por segundo (estacionario) | veredicto |
|---|---|---|---|
| 720p60 (`a4-r-720p60-diag`) | 240 en 3,977 s = **60,3 fps** | 60, 59, 59, 59 | ✅ ≥55 |
| 1080p60 (`a4-r-1080p60`) | 240 en 5,163 s = 46,5 fps | 54, 55, 59, 58, 57 | ⚠️ draw ≥55, frames nuevos <55 |
| 1080p60 (`a4-r-1080p60-ring2`) | 240 en 4,206 s = **57,1 fps** | 59, 59, 57, 53 | ✅ ≥55 |
| 1080p60 (`a4-r-1080p60-rep2`) | **0**, productor parado en `frame 0` | — | ❌ stall del arnés |

Salidas literales:
```
a4-r-720p60-diag/producer.log:  done frames=240 seconds=4.000 fps=60.00
a4-r-1080p60/producer.log:      done frames=240 seconds=5.180 fps=46.33
a4-r-1080p60-ring2/producer.log:done frames=240 seconds=4.129 fps=58.13
a4-r-1080p60-rep2/producer.log: frame 0 0.01s 0.00fps
```
Capturas: `research/results/a4-r-720p60-diag/screenshot-mid.png`,
`.../a4-r-1080p60-ring2/screenshot-mid.png`: el texto y el teclado siguen
visibles fuera del rectángulo de la imagen; la barra blanca del productor
(`bar = (f*4)%w`) permite leer el número de frame. No se observó derrame sobre
la toolbar.

**Decisión final tras el gate limpio:** ver `research/results/GATE_A4_RESULTS.md`.
Resumen: con acceso exclusivo desaparecieron los stalls de 0 acks (9 corridas
completas), el bucle vsync sostiene ≥55 fps de `traversal` en 720p60 y 1080p60 y
60 fps de frames nuevos en 720p60; por tanto **no se integra el overlay GLES**
para la composición. Matiz: en 1080p60 los frames nuevos quedan en 47,5–54,2 fps
por ~16,3 ms/frame de decode (read 4,2 + RGB→ARGB 7,2 + Bitmap 4,4 + ack 0,5),
no por Canvas. Si se exigen ≥55 frames únicos también a 1080p, el paso siguiente
es GLES con subida RGB24 directa alimentada por este bucle; el prototipo no
integrado está en `research/prototypes/gles-overlay/` y **no se compila**.

## Riesgos y lo que falta

- Los stalls con 0 acks aparecieron en varias repeticiones (v2–v5 de 720p y
  `rep2` de 1080p), siempre al reutilizar el teléfono tras una corrida previa,
  incluso con `am force-stop`. No está identificado: puede ser estado del
  productor/archivos `.ack` o de la sesión, no una regresión del bucle (las
  corridas que sí arrancan mantienen 60 acks/s). Temperatura medidas durante el
  stall: batería 295 (29,5 °C), zonas 32500/35200 — descarta thermal.
- 1080p60 tiene varianza: una pasada dio 46,5 fps de frames nuevos. Hace falta
  el gate del orquestador con 3 repeticiones para decidir si se acepta o si
  hay que revisar la ruta `t=s` a 1080p antes de culpar a la presentación.
- **No ejecutados** (parada inmediata por instrucción del orquestador): prueba
  de 360p24 con este APK, rotación/redimensionado, selección de texto,
  paneles partidos, `z<0`/placeholder/varias colocaciones. Con GLES no
  integrado, esos casos siguen exactamente en Canvas, pero no hay captura nueva
  que lo demuestre.
- El log `A4Ack` por frame es diagnóstico de investigación; si la rama pasa a
  release conviene eliminarlo (`scripts/prepare.py:544`).

## Gate pendiente (no ejecutado; el orquestador controla el dispositivo)

```sh
cd /home/leonisauro/Develop/Android/termux-apkc-gles
APKC_DEPS_HOME=/home/leonisauro/Develop/Research/termux-graphics-research/environment/apkc-deps-patched ANDROID_NDK_HOME=/home/leonisauro/opt/android-sdk/ndk/29.0.14206865 /home/leonisauro/Develop/Research/termux-graphics-research/scripts/build-lock.sh tcr -c 4 -m 5G -r 200M -t 2h sh scripts/build.sh
/home/leonisauro/Develop/Research/termux-graphics-research/scripts/device-lock.sh sh -c 'adb install -r build/app.apk && bash research/results/a4-measure-research.sh 1920 1080 240 60 a4-gate-1080p60'
bash research/results/a4-analyze.sh research/results/a4-gate-1080p60
```
Criterio: acks y `traversal` estacionarios ≥55 fps en 720p60 y 1080p60, sin
stalls, con texto y teclado visibles en la captura. Si el gate falla por stalls
de productor, primero arreglar `t=s`; GLES no arregla un productor que no envía.
