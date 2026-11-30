# Notas del port

Inventario del port de la aplicación Termux al formato de apkc. Los pasos de preparación están implementados; la compilación Android completa sigue pendiente de validación con SDK/NDK.

## Revisiones fijadas

- Termux app: `termux/termux-app@8629e632fcb95da272221be327db653fb24befe9`
- Constructor: `Leonisaurov/apkc@e7bfd01bdd76f829fe6a714dabb0749298efb629`
- Resolver Maven: `Leonisaurov/apkc-deps@753a1a458fec4cf00dbe550db487f66fde810e0a`

## Flujo preparado

1. `scripts/prepare.py` descarga la revisión fijada y combina las fuentes Java de los cuatro módulos en `src/`.
2. Copia los recursos de la app a `res/`, adapta el manifiesto con el package, SDK y valores que Gradle generaba, y genera `BuildConfig.TERMUX_PACKAGE_VARIANT`.
3. Crea AAR locales sintéticas para `termux-shared`, `terminal-emulator` y `terminal-view`. Solo transportan recursos, manifiesto y `R.txt`; las clases Java se compilan desde el árbol unificado.
4. `deps.json` fija las dependencias Maven externas. apkc-deps coloca JAR/AAR, recursos, manifests, alias R y bibliotecas nativas donde apkc los consume.
5. `scripts/build.sh` descarga los bootstraps fijados por hash, compila los tres módulos nativos para cuatro ABI, ejecuta `apkc-deps sync` y termina con `apkc build`.

El variant soportado ahora es `apt-android-7`. No se ejecuta Gradle para producir el APK final. Los fuentes importados, AAR temporales y resultados de construcción están excluidos de Git; `UPSTREAMS.lock`, `deps.json` y `bootstrap.lock.json` fijan las entradas.

## Validación pendiente

Este entorno no tiene Android SDK/NDK ni `javac`, así que no se ha ejecutado el flujo completo. Antes de considerar el port funcional, hay que construir con las versiones de herramientas documentadas, instalar el APK en un dispositivo de prueba y comprobar inicialización del bootstrap, terminal, ajustes, servicios, permisos y recursos. La firma de desarrollo no es compatible con la aplicación oficial ni con sus plugins.
