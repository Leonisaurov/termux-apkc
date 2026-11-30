# Termux con apkc

Adaptación del código fuente de la aplicación Android Termux al formato de proyecto de [apkc](https://github.com/Leonisaurov/apkc). Este repositorio contiene el importador y la configuración de construcción; **no modifica apkc**.

## Estado

El primer flujo de preparación ya está en el repositorio. Descarga la revisión de Termux fijada en `UPSTREAMS.lock`, prepara los módulos en la estructura de apkc, deja que [apkc-deps](https://github.com/Leonisaurov/apkc-deps) resuelva las dependencias Maven y construye las bibliotecas nativas y el bootstrap con el NDK. El APK final se empaqueta con apkc.

La construcción completa todavía no se ha ejecutado: este entorno no trae Android SDK/NDK ni `javac`. Por eso el resultado sigue siendo experimental y falta validar instalación y funcionamiento en un dispositivo.

## Requisitos

- JDK, Android SDK (incluye `aapt2`, `d8`, `zipalign`, `apksigner`) y Android NDK.
- Git y Python 3.
- `apkc` y `apkc-deps` instalados por separado. Los commits revisados están en `UPSTREAMS.lock`.

## Construir

Desde la raíz de este repositorio, ejecuta:

```sh
sh scripts/build.sh
```

El script descarga y comprueba los SHA-256 de los cuatro ZIP bootstrap del variant `apt-android-7`, compila los `.so` para arm64-v8a, armeabi-v7a, x86_64 y x86, sincroniza las dependencias y genera `build/app.apk`. Puedes indicar las rutas con las variables `APKC`, `APKC_DEPS` y `NDK_BUILD`.

Los fuentes y directorios generados se mantienen fuera del control de versiones. El importador los recrea desde el commit upstream fijado; las AAR locales sintéticas solo transportan recursos/manifiestos de los tres módulos Termux para que apkc-deps genere sus alias R.

## Releases de APK

El workflow [Build and release Termux APK](.github/workflows/release.yml) compila y publica una prerelease al recibir una etiqueta `apkc-v*`. También puede iniciarse manualmente desde Actions, indicando una etiqueta nueva. Verifica la firma antes de adjuntar `build/app.apk`. La compilación usa el SDK/NDK preinstalado en GitHub Actions y los commits fijados en `UPSTREAMS.lock`.

## Aviso de instalación

El APK usa el paquete `com.termux` y una firma de desarrollo local de apkc. No podrá actualizar la instalación oficial de Termux ni compartir firma con sus complementos. Android tampoco permite instalarlo junto a Termux oficial con el mismo paquete; desinstalar la aplicación existente puede borrar sus datos. Valídalo en un dispositivo de prueba y respalda los datos antes de sustituir una instalación.

El alcance es la aplicación principal (interfaz y terminal), no `termux-packages` ni las aplicaciones complementarias.

## Licencia

Termux se publica bajo GPL-3.0-only, con avisos y excepciones de licencia propios en partes del código. Consulta la licencia upstream y conserva los avisos de cada módulo y dependencia al redistribuir.
