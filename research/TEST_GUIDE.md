# TEST_GUIDE — protocolo en dispositivo

## Preparación

1. `adb devices -l` → `RFCNB036HWV device`.
2. `adb shell dumpsys thermalservice | head` → `Thermal Status: 0`; si hay
   throttling, esperar.
3. Batería > 50 %; luminosidad fija; orientación fija; modo avión si no se
   necesita red.
4. Un solo experimento a la vez. No hay `multi_tool_use`; usa una cola manual.

## Clips

```sh
bash scripts/generate-test-videos.sh results/clips 15
adb push results/clips/frameid-360x640-24fps.mp4 /sdcard/Download/f360p24.mp4
adb shell sha256sum /sdcard/Download/f360p24.mp4
```

Compara con `results/clips/manifest.tsv`. No compares corridas con clips
distintos.

## Ejecutar comandos dentro de Termux

- Teclado ADB: `adb shell input text "bash%s/sdcard/Download/x.sh"` (`%s` =
  espacio) + `adb shell input keyevent 66`.
- APK debuggable: `adb shell run-as com.termux ...` para leer/escribir en
  `files/`.
- Scripts en `/sdcard/Download`; Termux necesita `READ_EXTERNAL_STORAGE`
  (`adb shell pm grant com.termux android.permission.READ_EXTERNAL_STORAGE`).

## MPV

```sh
mpv --no-config --msg-level=all=warn --hwdec=no --profile=sw-fast \
    --vo=kitty --vo-kitty-use-shm=no --vo-kitty-alt-screen=no \
    --vo-kitty-width=360 --vo-kitty-height=640 \
    --untimed --frames=360 /sdcard/Download/f360p24.mp4
```

- No redirijas stdout a `/dev/null`: el VO escribe las imágenes ahí. Redirige
  sólo stderr al log.
- No uses `--input-terminal=no`: puede llenar el PTY y bloquear.
- Para tiempo real, quita `--untimed --frames`.
- Para el techo de decode, `--vo=null --untimed`.

## Captura y verificación

```sh
adb exec-out screencap -p > traces/screenshots/<fecha>-<caso>.png
```

Lee el número de frame incrustado. Un proceso que termina no prueba que se
hayan presentado píxeles. Captura al inicio, a mitad y al final.

## Trazas

```sh
adb shell atrace -a com.termux -c gfx view sched -t 10 > traces/<caso>.txt
```

Busca `Terminal.append`, `Terminal.render`, `Kitty.base64`, `Kitty.produce`,
`traversal`, `draw`, `postAndWait`. Suma duraciones; no mires sólo la mediana.

## Memoria compartida

```sh
adb push prototypes/shm-bench/shm_bench /data/local/tmp/
adb shell chmod 755 /data/local/tmp/shm_bench
adb shell /data/local/tmp/shm_bench memfdring 2764800 40
```

Productor y consumidor son procesos separados; el JSON incluye `errors` (debe
ser 0), `mbps` y percentiles. Para backpressure, añade `5000` (µs de delay).

## Sixel/iTerm2

```sh
mpv --no-config --vo=sixel --frames=30 --vo-sixel-width=360 \
    --vo-sixel-height=640 /sdcard/Download/f360p24.mp4
```

Captura antes/después; verifica cursor, alt-screen, restauración, color y
bandas. No declares arreglado sin captura.

## Regresión funcional

- Abrir/cerrar sesión, dos paneles, cambio de foco.
- Rotar, redimensionar, segundo plano y reanudar.
- Scrollback con texto e imagen; selección; teclado.
- `tmux`, SSH (sin SHM remoto).
- Matar el cliente a mitad; el terminal debe seguir vivo.

## Registro

Cada corrida: fecha, dispositivo, APK (SHA-256), clip (SHA-256), comando
literal, salida, captura, temperatura. Guarda en `results/` y `traces/`.
