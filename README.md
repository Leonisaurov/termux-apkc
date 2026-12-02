# Termux con apkc

Adaptación del código fuente de la aplicación Android Termux al formato de proyecto de [apkc](https://github.com/Leonisaurov/apkc). Este repositorio contiene el importador y la configuración de construcción; **no modifica apkc**.

## Estado

El port prepara los módulos de Termux para apkc, compila las bibliotecas nativas y el bootstrap con el NDK, sincroniza las dependencias Maven con [apkc-deps](https://github.com/Leonisaurov/apkc-deps) y empaqueta el APK con apkc.

GitHub Actions ha compilado y firmado el APK en CI. La instalación y el funcionamiento aún deben validarse en un dispositivo Android; el port sigue siendo experimental.

## Requisitos

- JDK, Android SDK (incluye `aapt2`, `d8`, `zipalign`, `apksigner`) y Android NDK.
- Git y Python 3.
- `apkc` y `apkc-deps` instalados por separado. Los commits revisados están en `UPSTREAMS.lock`.

## Construir

Desde la raíz de este repositorio, ejecuta:

```sh
sh scripts/build.sh
```

El script descarga y comprueba los SHA-256 de los cuatro ZIP bootstrap del variant `pacman-android-7`, compila los `.so` para arm64-v8a, armeabi-v7a, x86_64 y x86, sincroniza las dependencias y genera `build/app.apk`. Este variant requiere Android 7 (API 24) o posterior. Puedes indicar las rutas con las variables `APKC`, `APKC_DEPS` y `NDK_BUILD`.

El APK combina Termux `v0.119.0-beta.3` con el motor de terminal del proyecto Termux Launcher fijado en `UPSTREAMS.lock`. Este motor admite Sixel, imágenes inline de iTerm2 (`OSC 1337`, también multipart) y Kitty Graphics Protocol.

El decodificador Sixel escribe el bitmap por bandas de seis filas, agrupando todas las pasadas de color de cada banda. Sixel e iTerm2 reutilizan el rectángulo de origen al dibujar cada celda. Kitty admite imágenes animadas, escribe por bloques los bytes de las transmisiones directas y decodifica los bitmaps fuera del hilo de la terminal. En Android, para mostrar un archivo local con Kitty se puede usar `kitten icat --transfer-mode=file foto.png`. El modo de memoria compartida de Kitty (`t=s`) no está disponible. La fluidez del vídeo depende del emisor, la resolución, el transporte y el dispositivo.

En `~/.termux/termux.properties` se pueden definir, por ejemplo:

```properties
terminal-font-size = 14
shortcut.next-session-key = CTRL+ALT+RIGHT
shortcut.previous-session-key = CTRL+ALT+LEFT
shortcut.split-pane-vertical-key = CTRL+ALT+SHIFT+V
shortcut.split-pane-horizontal-key = CTRL+ALT+SHIFT+H
shortcut.close-pane-key = CTRL+ALT+W
shortcut.focus-pane-left-key = ALT+LEFT
shortcut.focus-pane-right-key = ALT+RIGHT
shortcut.focus-pane-up-key = ALT+UP
shortcut.focus-pane-down-key = ALT+DOWN
shortcut.move-pane-left-key = ALT+SHIFT+LEFT
shortcut.move-pane-right-key = ALT+SHIFT+RIGHT
shortcut.move-pane-up-key = ALT+SHIFT+UP
shortcut.move-pane-down-key = ALT+SHIFT+DOWN
shortcut.resize-pane-left-key = CTRL+ALT+SHIFT+LEFT
shortcut.resize-pane-right-key = CTRL+ALT+SHIFT+RIGHT
shortcut.resize-pane-up-key = CTRL+ALT+SHIFT+UP
shortcut.resize-pane-down-key = CTRL+ALT+SHIFT+DOWN
```

Ctrl+Alt+Derecha avanza de sesión y desde la última vuelve a la primera; Ctrl+Alt+Izquierda retrocede y desde la primera vuelve a la última. Las sesiones pueden contener paneles anidados en horizontal o vertical: toca un panel para enfocarlo, arrastra el divisor para ajustar su tamaño, usa Alt+flechas para cambiar el foco, Alt+Shift+flechas para intercambiar el panel activo con el vecino y Ctrl+Alt+Shift+flechas para redimensionarlo. Ctrl+Alt+Shift+V/H divide el panel y Ctrl+Alt+W cierra el panel activo. Cada panel ejecuta su propio shell y los secundarios no aparecen como sesiones separadas en el selector. El límite de sesiones de Termux también se aplica a los paneles.

El APK se firma con la clave de prueba pública y no confiable que Termux incluye para sus builds de GitHub. Es una firma compartida, no una clave oficial privada: cualquier persona puede crear APKs y actualizaciones que Android acepte con esa identidad. No instales APKs de fuentes desconocidas.

Los fuentes y directorios generados se mantienen fuera del control de versiones. El importador los recrea desde el commit upstream fijado; las AAR locales sintéticas solo transportan recursos/manifiestos de los tres módulos Termux para que apkc-deps genere sus alias R.

## Releases de APK

El workflow [Build and release Termux APK](.github/workflows/release.yml) compila y publica una prerelease al recibir una etiqueta `apkc-v*`. También puede iniciarse manualmente desde Actions, indicando una etiqueta nueva. Verifica la firma antes de adjuntar el APK. La compilación usa el SDK/NDK preinstalado en GitHub Actions y los commits fijados en `UPSTREAMS.lock`.

## Aviso de instalación

El APK usa el paquete `com.termux` y la clave de prueba compartida de los builds de GitHub de Termux. No podrá actualizar la instalación oficial de Termux ni compartir firma con sus complementos. Android tampoco permite instalarlo junto a Termux oficial con el mismo paquete; desinstalar la aplicación existente puede borrar sus datos. Respalda los datos antes de sustituir una instalación.

El alcance es la aplicación principal (interfaz y terminal), no `termux-packages` ni las aplicaciones complementarias.

## Licencia

Termux se publica bajo GPL-3.0-only, con avisos y excepciones de licencia propios en partes del código. Consulta la licencia upstream y conserva los avisos de cada módulo y dependencia al redistribuir.
