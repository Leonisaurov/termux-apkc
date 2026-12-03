# BUILD_GUIDE — compilar con APKC

## Requisitos verificados

| Herramienta | Ruta/versión |
|---|---|
| Android SDK | `~/opt/android-sdk` (build-tools 35.0.1, platforms 36) |
| NDK | `~/opt/android-sdk/ndk/29.0.14206865` |
| JDK | `~/opt/jdk21` |
| apkc | `~/go/bin/apkc` @ `e7bfd01` |
| apkc-deps | `~/Develop/Python/apkc-deps` @ `20b3fa3` |
| Python | 3.14 |
| tcr | `~/.local/bin/tcr` |

## Pitfall obligatorio: apkc-deps

`scripts/build.sh` del proyecto **no** parchea apkc-deps, pero el CI sí
(`.github/workflows/release.yml:111`). En un host limpio el build falla con:

```
style attribute 'attr/layout (aka com.termux:attr/layout)' not found
```

Causa: AppCompat y Material declaran `declare-styleable name="SearchView"`;
apkc-deps aplica `last-declared-wins` y descarta el de AppCompat, dejando
huérfanas sus referencias. aapt2 no admite styleables duplicados.

Solución reproducible:

```sh
rsync -a --exclude=.git --exclude=__pycache__ \
  ~/Develop/Python/apkc-deps/ \
  ~/Develop/Research/termux-graphics-research/environment/apkc-deps-patched/
python3 sources/termux-apkc/scripts/patch_apkc_deps.py \
  ~/Develop/Research/termux-graphics-research/environment/apkc-deps-patched/apkc-deps
export APKC_DEPS_HOME=~/Develop/Research/termux-graphics-research/environment/apkc-deps-patched
```

## Build de línea base

```sh
cd ~/Develop/Research/termux-graphics-research/sources/termux-apkc
APKC_DEPS_HOME=... tcr -c 4 -m 5G -r 200M -t 2h sh scripts/build.sh
```

- `tcr -r 200M` evita que el guard de RAM libre mate el build (pasó con 4 GiB).
- Salida: `build/app.apk` (~146,9 MB, 4 ABIs + bootstrap).
- Firma: `testkey_untrusted.jks` (clave pública de pruebas de Termux).
- SHA-256 línea base: `3661acf045e8f6bdde82159f9a5e84dfe0fc3ab3061212e0a27b39e28b54928a`.

## Build de investigación (debuggable)

```sh
APKC_DEPS_HOME=... tcr -c 4 -m 5G -r 200M -t 2h \
  bash scripts/build-debug.sh
```

`scripts/build-debug.sh` replica `build.sh` y añade
`android:debuggable="true"` con `scripts/make-manifest-debuggable.py`. Esto
permite `run-as com.termux` y `atrace -a com.termux`. No usar este APK en
release; el CI firma el release.

## Aplicar el parche de producto

El parche se aplica **después** de los existentes:

```sh
cd <checkout>
git apply --directory=src patches/graphics-overhead.patch \
                             patches/sixel-batched-pixels.patch
git apply --directory=src patches/kitty-transport-optimizations.patch
```

En el flujo de `prepare.py`, añadir el tercer `git apply` en la lista de
`run([...])` de la línea ~1202, o concatenar los parches.

## Verificación del APK

```sh
$HOME/opt/android-sdk/build-tools/35.0.1/apksigner verify --verbose build/app.apk
$HOME/opt/android-sdk/build-tools/35.0.1/aapt2 dump badging build/app.apk | head
adb install -r build/app.apk
```

El paquete es `com.termux`, versionCode 1022, minSdk 24, targetSdk 28. No hay
Termux oficial instalado en el dispositivo de pruebas, así que la instalación
no sobrescribe datos personales. En otro dispositivo, **pedir autorización**
antes de instalar sobre una instalación existente.
