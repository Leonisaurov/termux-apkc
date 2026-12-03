# Integración final de gráficos — `feat/graphics-final`

Fecha: 2026-12-03. Dispositivo en exclusiva: `RFCNB036HWV` (SM-G781U, Android 13, API 33).
Rama: `feat/graphics-final`, creada desde `feat/ts-security`/`c1a8ccd`. Sin push.

## Qué se integró

1. `t=s` seguro de `feat/ts-security`: `ts-file-secure.patch` +
   `patches/java/TsSecureFile.java` (`O_NOFOLLOW`/`fstat`/`pread`, ack tras
   presentación, presupuesto separado, watchdog).
2. Bucle vsync “último frame gana” de `feat/gles-renderer`: copia literal de
   `patch_vsync_invalidate` en `scripts/prepare.py:528` y su llamada en
   `:1259`. Verificado byte-a-byte contra el worktree GLES (2124 chars,
   `function identical: True`). En `src/com/termux/view/TerminalView.java:1009-1022`
   y `:1058`.
3. Parche 360p24: `kitty-transport-optimizations.patch` en
   `scripts/prepare.py:1251`.

Orden verificado en `prepare.py`: parches existentes → kitty (`:1251`) →
secure (`:1252`) → staging de `TsSecureFile.java` (`:1255`) →
`patch_vsync_invalidate` (`:1259`).

**No incluidos**: overlay GLES (sin `GLES20`/`EGL` en el APK; `KittyLayerPainter`
sigue siendo Canvas), `ts-file-async-prototype.patch`, `patch_ts_imports`, ni
contadores `Perf`/`A4Ack`/`A4Stage`. Único log: `TsSecureFile.debug()`
(`patches/java/TsSecureFile.java:61-66`), apagado por defecto y activable con
`setprop log.tag.TermuxTsSecure DEBUG`.

## Hallazgo y arreglo durante la integración

La combinación de ack-tras-presentación con la coalescencia vsync dejaba frames
que nunca se dibujaban: el watchdog de 500 ms emitía error-acks y el productor
se estancaba. Primera medición (APK `681685c5…`, antes del arreglo):

```
dir: research/results/final-720p30
t=s accept: events=106 span_s=4.459 avg_fps=23.8
t=s ack ok: events=79 span_s=4.398 avg_fps=18.0
t=s error acks: 21
```

Arreglo en dos pasos, ambos confirmados por medición:

- `patches/java/TsSecureFile.java:213-221`: al llegar un frame más nuevo para
  el mismo ack slot, se libera el anterior con su propio seq (`superseded ack`).
- `patches/java/TsSecureFile.java:53,225-227,253-259`: watchdog de 120 ms que
  libera con seq de éxito (`coalesced ack`) para frames coalescidos; los
  error-acks quedan reservados a rechazos reales (`:266`).

Tras el arreglo, `final-720p30-r3`: `accept 120 / ack 120 / error 0`, productor
`done frames=120 seconds=4.000 fps=30.00`.

## Build / firma / instalación

Comando literal (tres pasadas; la última es la definitiva):

```
APKC_DEPS_HOME=/home/leonisauro/Develop/Research/termux-graphics-research/environment/apkc-deps-patched ANDROID_NDK_HOME=/home/leonisauro/opt/android-sdk/ndk/29.0.14206865 /home/leonisauro/Develop/Research/termux-graphics-research/scripts/build-lock.sh tcr -c 4 -m 5G -r 200M -t 2h sh scripts/build.sh
```

Salidas: `[apkc] finished in 1m48.149896096s` (`final-build.log`),
`1m48.649373565s` (`final-build2.log`), `1m47.534135004s` (`final-build3.log`),
todas `BUILD_RC=0`. El APK final es el de la tercera pasada:

```
sha256sum build/app.apk
8a21016d542fc2f7f78118c83d2fad5d5485d5ab2de8436dcf8fe2995fa26c77  build/app.apk
```

```
apksigner verify --print-certs build/app.apk
Verifies
Verified using v2 scheme (APK Signature Scheme v2): true
Signer #1 certificate DN: CN=APK Signer, OU=Earth, O=Earth
Signer #1 certificate SHA-256 digest: b6da01480eefd5fbf2cd3771b8d1021ec791304bdd6c4bf41d3faabad48ee5e1
```

Instalación:

```
device-lock.sh sh -c 'adb install -r build/app.apk'
Performing Streamed Install
Success
```

## Gate de resultados

| Caso | Acciones (acept/ack/error) | Acks/s | `traversal` estacionario | Veredicto |
|---|---|---|---|---|
| 360p24 MPV real | 0 acks (ruta Base64/PTY) | — | — | ✅ 15225–16063 ms, frame `F 193 / 0:00:08` |
| 720p30 `t=s` | 120 / 120 / 0 | 30,3 | — | ✅ 120/120, productor 4,000 s |
| 1080p30 `t=s` | 120 / 120 / 0 | 28,2 | — | ✅ 120/120, productor 4,242 s |
| 720p60 `t=s` | 240 / 240 / 0 | **57,9** | 59, 58, 56 (B/s) | ✅ ≥55 en acks y presentación |
| 1080p60 `t=s` | 215 / 215 / 0 y 218 / 218 / 0 | 44,6 / 46,8 | 59, 60, 55, 59 y 59, 60, 59, 55 | ⚠️ presentación ≥55; frames únicos <55 → límite del decodificador, **sin GLES** |

Salidas literales de los analizadores:

```
final-720p30-r3:
t=s accept: events=120 span_s=3.966 avg_fps=30.3
t=s ack ok: events=120 span_s=3.960 avg_fps=30.3
t=s error acks: 0
final-1080p30:
t=s accept: events=120 span_s=4.255 avg_fps=28.2
t=s ack ok: events=120 span_s=4.260 avg_fps=28.2
t=s error acks: 0
final-720p60:
traversal(B): events=313 span_s=11.007 avg_fps=28.4
  per second: [33, 52, 59, 58, 56, 48, 0, 0, 1, 0, 5, 1]
t=s ack ok: events=240 span_s=4.144 avg_fps=57.9
t=s error acks: 0
final-1080p60:
traversal(B): events=361 span_s=6.862 avg_fps=52.6
  per second: [32, 52, 59, 60, 55, 59, 44]
t=s ack ok: events=215 span_s=4.826 avg_fps=44.6
t=s error acks: 0
final-1080p60-r2:
traversal(B): events=355 span_s=10.123 avg_fps=35.1
  per second: [43, 37, 59, 60, 59, 55, 40, 0, 0, 0, 2]
t=s ack ok: events=218 span_s=4.656 avg_fps=46.8
t=s error acks: 0
```

Las medias globales de `traversal` incluyen calentamiento y la cola después de
que el productor termina; la columna “estacionario” son los buckets centrales
de 1 s. Capturas: `final-360p24/screenshot-mid.png`,
`final-720p30-r3/screenshot-mid.png`, `final-1080p30/screenshot-mid.png`,
`final-720p60/screenshot-mid.png`, `final-1080p60/screenshot-mid.png`.

## Adversarias `t=s`

```
device-lock.sh bash research/results/final-adversarial.sh
pid=13760
case1 symlink / case2 fifo / case3 truncated / case4 huge / case5 device /
case6 ack-symlink / case7 valid / case8 producer-killed / DONE
TermuxTsSecure: reject code=3 reason=symlink, FIFO or device rejected
TermuxTsSecure: reject code=3 reason=symlink, FIFO or device rejected
TermuxTsSecure: reject code=5 reason=size mismatch or short read
TermuxTsSecure: reject outside-tmp path
TermuxTsSecure: ack reject code=3
TermuxTsSecure: reject huge s=2600 v=2200
fatal/sigbus: 0
```

✅ Símbolo, FIFO, truncado, path fuera de tmp, `.ack` symlink y 2600×2200
rechazados; frame válido aceptado; productor matado sin crash. Captura:
`final-adversarial/screenshot.png`.

## Interacción y no regresión

```
device-lock.sh bash research/results/final-interaction.sh
termux pid after rotation: 14011
producer tail: frame 1020 17.19s 59.34fps
fatal/sigbus: 0
```

Capturas inspeccionadas visualmente en `final-interaction/`:

- `keyboard-video.png`: teclado y toolbar visibles; vídeo confinado al rectángulo.
- `selection-video.png`: tiradores de selección y menú “Copiar / Más…” sobre el
  texto; imagen intacta.
- `split-video.png`, `split-drag-mid.png`, `split-after-drag.png`: dos paneles;
  vídeo sólo en el izquierdo, sin derrame al derecho al dividir ni al arrastrar.
- `rotation-landscape.png`, `rotation-restored.png`: rotación y vuelta sin
  crash; `pidof com.termux` = 14011 tras rotar.

## Decisiones / deuda

- No se integra GLES. En 1080p60 la presentación (`traversal`) llega a 55–60
  fps, pero los frames únicos quedan en 44,6–46,8 fps: el cuello es el
  productor/decodificador (APC + RGB→ARGB + Bitmap), no Canvas. Cumplir ≥55
  frames únicos a 1080p exigiría otra ruta (GLES RGB24 directo), no este
  cambio.
- El ack de un frame coalescido se escribe con su seq (éxito de flujo), no con
  `UINT64_MAX`: es una liberación de slot, no prueba de presentación. Los frames
  dibujados siguen acked desde `KittyLayerPainter.onFramePresented`.
- `log.tag.TermuxTsSecure` se usa sólo durante las mediciones; se restablece al
  terminar. Los logs de investigación A4 no existen en esta rama.

## Estado final del teléfono

```
device-lock.sh sh -c 'adb shell setprop log.tag.TermuxTsSecure INFO; adb shell getprop log.tag.TermuxTsSecure; adb shell am force-stop com.termux; adb shell am start -n com.termux/.app.TermuxActivity >/dev/null; sleep 3; adb shell pidof com.termux; adb shell settings get system user_rotation; p=$(adb shell pm path com.termux | sed "s/package://" | tr -d "\r"); adb shell sha256sum "$p"; adb exec-out screencap -p > research/results/final-phone-stable.png'
INFO
14491
0
8a21016d542fc2f7f78118c83d2fad5d5485d5ab2de8436dcf8fe2995fa26c77  /data/app/~~h6_xRzFqT5H8FMYVYMynEA==/com.termux-wfDvBviQFNUL7Q1Oe-envQ==/base.apk
```

El SHA del APK instalado coincide con `build/app.apk`. Captura final:
`research/results/final-phone-stable.png` (panel único, teclado visible,
vertical, sin vídeo). Flag de diagnóstico apagado (`INFO`).

## Fix de producción 4095 (post-QA)

QA confirmó que `new byte[4096]` no es múltiplo de 3: el decodificador por
tabla escribe 3 bytes por cuarteto y, al llenarse el lote justo en 4096, el
siguiente grupo escribe `batch[4096]` → `ArrayIndexOutOfBoundsException`. El
árbol de tests ya tenía `4095`; el build no. Corrección en
`patches/graphics-overhead.patch:15` y en el árbol generado
`src/com/termux/terminal/KittyGraphicsProtocol.java:177`. Sin tocar el flush:
4095 = 3×1365, así que el bucle sigue vaciando el lote al llenarse.

Rebuild (mismo comando APKC/tcr), `fix4095-build.log`:
`[apkc] finished in 1m53.113526875s`, `BUILD_RC=0`.

```
sha256sum build/app.apk
32c3b80f672af53b9db2e9b07a791a3f20c4b5a36409a94f6694a73cb4237714  build/app.apk
apksigner verify --verbose build/app.apk
Verifies
Verified using v2 scheme (APK Signature Scheme v2): true
adb install -r build/app.apk → Success
adb shell sha256sum $(pm path com.termux)
32c3b80f672af53b9db2e9b07a791a3f20c4b5a36409a94f6694a73cb4237714  .../base.apk
```

Re-verificación (ruta Base64/streaming de MPV y receptor seguro):

| Caso | Salida | Veredicto |
|---|---|---|
| 360p24 MPV real | `rc=0 ms=15225/15246/15750/16046/16063`, `AIOOBE/FATAL: 0`, captura `fix4095-360p24/screenshot-mid.png` con frame `F 36` | ✅ |
| 720p30 `t=s` | `accept 120 / ack 120 / error 0`, productor `done frames=120 seconds=4.000 fps=30.00` | ✅ |
| 720p60 `t=s` | `ack 240 span_s=4.126 avg_fps=58.2`, `traversal` 59/57/58, 0 errores | ✅ |
| 1080p60 `t=s` | `ack 222 span_s=5.447 avg_fps=40.8`, `traversal` 59/54/59/59, 0 errores | ⚠️ mismo límite del decodificador ya documentado; sin GLES |

`grep -cE 'ArrayIndexOutOfBounds|FATAL EXCEPTION|SIGBUS'` = 0 en los tres
`logcat.txt` nuevos. Estado final: flag `INFO`, `pidof=22471`, rotación `0`,
batería 85 %, captura `fix4095-phone-stable.png`.

## Commits

```
6e4277e integrate: add A4 vsync invalidate loop to secure graphics branch
24e3930 fix(ts): ack superseded frames immediately under vsync coalescing
09c0b37 fix(ts): release coalesced ack slots at 120 ms instead of error-acking
9bba549 docs: record final graphics integration gates, harnesses and captures
116f25c docs: record final installed APK and stable phone state
a7c9e69 fix(kitty): make stream batch length divisible by three (4095)
```
