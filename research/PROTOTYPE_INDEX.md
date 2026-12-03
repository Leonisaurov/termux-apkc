# PROTOTYPE_INDEX — artefactos funcionales

## 1. Sonda IPC/memoria

- Ruta: `prototypes/native-probe/probe_android_ipc.c`
- Binario: `prototypes/native-probe/probe_android_ipc` (arm64, API 33)
- Compilar:
  ```sh
  NDK=~/opt/android-sdk/ndk/29.0.14206865
  $NDK/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android33-clang \
      -O2 -o probe_android_ipc probe_android_ipc.c -ldl
  ```
- Ejecutar: `adb push ... /data/local/tmp/ && adb shell /data/local/tmp/probe_android_ipc`
- Salida: `results/device/ipc-probe.txt`
- Estado: ✅ ejecutado en dispositivo.

## 2. Kitty pump

- Ruta: `prototypes/kitty-pump/kitty_pump.c`
- Uso: `kitty_pump W H FRAMES IMAGE_ID FPS [CHUNK]`
  - `IMAGE_ID=0` → `a=T` sin `i=` (MPV actual).
  - `IMAGE_ID>0` → `a=T,i=ID` (reemplazo en store).
- Compilar con NDK (arm64, API 33).
- En Termux: copiar a `$TMPDIR`, `chmod 755`, ejecutar; stdout debe ser el
  terminal.
- Script de device: `scripts/device-pump2.sh` (`id frames chunk [w h]`).
- Estado: ✅ 4,4→27,35 fps según configuración; patrón visible por captura.

## 3. Bench de memoria compartida

- Ruta: `prototypes/shm-bench/shm_bench.c`
- Modos: `base64`, `file`, `memfd`, `memfdring`, `ashmemring`.
- Uso: `shm_bench <mode> <frame_bytes> <frames> [delay_us]`
- Productor/consumidor: `fork` (procesos separados), checksum FNV-1a,
  `CLOCK_MONOTONIC`.
- Salida: JSON por línea.
- Script de matriz: `scripts/device-shm-bench.sh`.
- Datos: `results/device/shm-results.jsonl`.
- Estado: ✅ 364–515 MB/s ring; 214–240 memfd; 132–205 file; 91 base64.
- Limitación: `ashmemring` no probado aún (ASharedMemory existe; falta
  ejecutar el modo).

## 3b. t=s archivo (prototipo)

- Parche: `patches/ts-file-prototype.patch`
- Receptor: `KittyGraphicsProtocol` acepta `t=s` como ruta bajo `$TMPDIR`.
- Productor: `kitty_pump` con `KITTY_SHM_PATH` (archivo RGB + APC `t=s`).
- Scripts: `scripts/device-ts-test.sh`, `device-ts-bench.sh`,
  `device-ts-paced.sh`.
- Resultado: 720p renderiza; 720p10 procesa ~20/30 frames en 6 s; no sostiene
  30 fps por lectura síncrona en el hilo principal.
- Estado: ⚠️ prototipo funcional, rendimiento no validado.

## 4. APK de investigación

- `builds/artifacts/app-baseline-1e7a3db.apk` (línea base).
- `builds/artifacts/app-optimized-research-2026-12-02.apk` (parche + trazas).
- Firma: `testkey_untrusted.jks`; instalable con `adb install -r`.
- Estado: ✅ instalada y validada en SM-G781U.

## 5. Parche de producto

- `patches/kitty-transport-optimizations.patch`
- Aplica tras los parches existentes; verificado contra el árbol limpio.
- Cambios: cola/slice, Base64 tabla, reemplazo anónimo.
- Estado: ✅ aplica limpio; ⏳ faltan tests JVM.

## 6. Scripts de dispositivo

| Script | Uso |
|---|---|
| `scripts/device-probe.sh` | versiones/opciones de MPV |
| `scripts/device-mpv-bench.sh` | batería MPV (primera versión) |
| `scripts/device-mpv-final.sh` | 360 frames untimed |
| `scripts/device-mpv-realtime.sh` | 15 s real-time |
| `scripts/device-pty-sink.sh` | throughput de texto |
| `scripts/device-shm-bench.sh` | matriz SHM |
| `scripts/generate-test-videos.sh` | clips deterministas |

## 7. Qué falta

- Prototipo receptor `t=s` en Java (no existe aún).
- Parche MPV `vo_kitty.c` (no existe aún).
- Renderer GLES/AHB (no existe aún).
- Tests JVM de los cambios.
