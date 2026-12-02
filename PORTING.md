# Notas del port

Inventario del port de la aplicación Termux al formato de apkc. El APK se ha compilado y firmado con el SDK y el NDK de CI.

## Revisiones fijadas

- Termux app y motor de terminal de Termux Launcher: revisiones fijadas en `UPSTREAMS.lock`
- Constructor: `Leonisaurov/apkc@e7bfd01bdd76f829fe6a714dabb0749298efb629`
- Resolver Maven: `Leonisaurov/apkc-deps@753a1a458fec4cf00dbe550db487f66fde810e0a`

## Flujo preparado

1. `scripts/prepare.py` descarga las revisiones fijadas, combina las fuentes Java de los cuatro módulos en `src/` y aplica los parches gráficos a las fuentes generadas.
2. Copia los recursos de la app a `res/`, adapta el manifiesto con el package, SDK y valores que Gradle generaba, y genera `BuildConfig.TERMUX_PACKAGE_VARIANT`.
3. Crea AAR locales sintéticas para `termux-shared`, `terminal-emulator` y `terminal-view`. Solo transportan recursos, manifiesto y `R.txt`; las clases Java se compilan desde el árbol unificado.
4. `deps.json` fija las dependencias Maven externas. apkc-deps coloca JAR/AAR, recursos, manifests, alias R y bibliotecas nativas donde apkc los consume.
5. `scripts/build.sh` ejecuta `apkc-deps sync`, completa el manifiesto, descarga y verifica los bootstraps fijados por hash, compila los tres módulos nativos para cuatro ABI y termina con `apkc build`.

El variant soportado es `pacman-android-7`. El APK final se genera con apkc. Git excluye las fuentes importadas, los AAR temporales y los resultados de construcción. `UPSTREAMS.lock`, `deps.json` y `bootstrap.lock.json` fijan las entradas.

## Validación pendiente

- Instalar el APK en un dispositivo de prueba y comprobar la inicialización del bootstrap, la terminal, los ajustes, los servicios, los permisos y los recursos.
- Probar imágenes Sixel, iTerm2 inline y Kitty en Android, incluidos el desplazamiento y el redimensionamiento de la terminal.
- Medir los fotogramas presentados, el tiempo de fotograma y el uso de memoria con la misma secuencia, resolución y transporte antes y después de los cambios de rendimiento.

La firma de desarrollo no es compatible con la aplicación oficial ni con sus plugins.
