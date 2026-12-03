# Auditoría: MPV Kitty y memoria compartida en Android

Fecha: 2026-12-03  
Repo auditado: `Leonisaurov/termux-apkc`, `a90f7248e0b986c3c5f510d5d8d6e84fd9ac31c8`  
Motor de terminal: `PickleHik3/termux-launcher`, `67794593008a8b4e6cac1274085aaeb9347d1976`  
MPV del paquete Termux: tag `v0.42.0`, commit `b0841e8c4d156b8403dc1876c4cbd9011eb583f3`  
Receta consultada: `termux-pacman/termux-packages`, checkout `ca52db5ef0c04c4c3045a707f2511d7ec399092a` (rama `master` al auditar).

## Resultado de la comprobación de `posix-shm`

La receta de MPV fija la versión `0.42.0` y su archivo fuente (`packages/mpv/build.sh`) no deshabilita la característica `posix-shm`. Esto no habilita por sí mismo `shm_open`: MPV la detecta durante la configuración. En el `meson.build` de MPV `v0.42.0`, la característica se activa únicamente cuando `cc.has_function('shm_open', prefix: '#include <sys/mman.h>')` pasa. `video/out/vo_kitty.c` usa `#if HAVE_POSIX_SHM`; cuando no se compila, `--vo-kitty-use-shm=yes` falla en `preinit()` con “Shared memory support is not available on this platform.”

El build de Termux usa Bionic y `TERMUX_PKG_API_LEVEL=24` por defecto (`scripts/build/termux_step_setup_variables.sh` en el checkout de `termux-packages`). La prueba no depende solo de esa API mínima: el NDK r29 usado por este entorno (`29.0.14206865`) declara en `sysroot/usr/include/bits/posix_limits.h` que `_POSIX_SHARED_MEMORY_OBJECTS` no está disponible y explica: “mmap/munmap are implemented, but shm_open/shm_unlink are not.” Un probe de compilación con los wrappers `aarch64-linux-android24-clang`, `aarch64-linux-android26-clang` y `aarch64-linux-android35-clang` produjo en los tres casos `call to undeclared function 'shm_open'`. Por tanto, para el toolchain Android/Bionic inspeccionado Meson detecta `shm_open` como ausente y MPV se compila sin `HAVE_POSIX_SHM`. Subir el API mínimo a 26 o superior no resuelve esta carencia en Bionic.

Prueba reproducible, desde un host con NDK r29:

```c
#include <sys/mman.h>
#include <fcntl.h>
int main(void) { return shm_open("/probe", O_CREAT | O_RDWR, 0600); }
```

```sh
NDK="$ANDROID_NDK_HOME/toolchains/llvm/prebuilt/linux-x86_64/bin"
for api in 24 26 35; do
  "$NDK/aarch64-linux-android${api}-clang" probe-shm.c -o "probe-shm-$api"
done
```

El probe falla por la ausencia de declaración, no por un error de `mmap`. La receta tampoco pasa un `-Dposix-shm` forzado; Meson no ofrece una implementación POSIX que se pueda activar con un flag cuando la función de Bionic falta. El `build.sh` descargado tuvo SHA-256 `93672939dc32c1436952696e15b1a567af9f468a12e4c867dc432bbcaf75d2e1`.

## Qué hace MPV `vo_kitty`

El código de `video/out/vo_kitty.c` de MPV `v0.42.0` registra `video_out_kitty`. Convierte cada cuadro a RGB24 mediante swscale. Con `use-shm=no`, codifica el buffer completo en Base64 y lo transmite por el protocolo gráfico Kitty en fragmentos de hasta 4096 bytes. Con `use-shm=yes`, crea un objeto mediante `shm_open("/mpv-kitty-%p", O_CREAT | O_RDWR, 0600)`, lo dimensiona con `ftruncate()`, lo mapea con `mmap(MAP_SHARED)`, codifica el nombre en Base64 y manda `t=s`. Antes de reutilizar el buffer, espera a la presentación; al cerrar, desmapea, cierra y desvincula el objeto.

No usa `memfd_create`, `ASharedMemory` ni transferencia de descriptores. Un `memfd` no tiene el nombre POSIX que MPV envía al terminal y el protocolo no transporta un descriptor SCM_RIGHTS. En Android sí hay `mmap`/`munmap`, pero no existe la pareja `shm_open`/`shm_unlink` necesaria para la implementación POSIX actual.

El archivo `packages/mpv/build.sh` consultado declara MPV `0.42.0`, configura `-Dwayland=disabled` y no contiene parche de `vo_kitty` ni override de `posix-shm`. El repositorio APKC inspeccionado fija la release bootstrap de pacman, pero no incorpora ni fija la receta fuente de MPV como un componente propio; no hay un binario `mpv` del paquete disponible en este checkout para contrastar sus features runtime. La conclusión de compilación corresponde al build config de Termux/Bionic verificado, no a una inspección de un APK MPV instalado.

## Vía viable sin cambiar ABI ni bootstrap

No es viable habilitar la implementación POSIX de `vo_kitty` mediante una opción de la receta con Bionic. Tampoco se debe declarar `HAVE_POSIX_SHM` manualmente: quedaría un binario con referencias a funciones que no existen. Un port de `shm_open` que solo cree un archivo internamente tampoco basta mientras el receptor Java siga interpretando el nombre como objeto POSIX.

La ruta viable es una **extensión emparejada de Termux**, con dos cambios coordinados:

1. Un parche versionado a la receta de MPV y su fuente `vo_kitty.c` cambia el buffer compartido POSIX por un archivo mapeado dentro del directorio privado temporal de Termux. MPV crea un nombre aleatorio exclusivo con permisos de propietario, dimensiona el archivo y usa `mmap(MAP_SHARED)`. Emite la ruta en el payload `t=s` usando el escape/base64 que exige Kitty y conserva el mapeo durante su vida útil; elimina el archivo al terminar.
2. El receptor de Termux acepta únicamente esa convención propia: ruta dentro del `files/usr/tmp` canónico de la instalación Termux, nombre aleatorio con formato cerrado, archivo regular del UID de la app, sin bits de grupo/otros ni symlink, tamaño y rango validados sin overflow. Abre con `O_RDONLY | O_NOFOLLOW`, verifica el descriptor con `fstat` y mapea en solo lectura. El ciclo de vida debe permitir que MPV reutilice el archivo para cuadros posteriores y debe limpiar archivos obsoletos de forma limitada.

La propuesta de contrato examinada usa `$TMPDIR/.kitty-shm-<32 hex>` (token aleatorio de 128 bits), `O_CREAT | O_EXCL | O_RDWR | O_CLOEXEC | O_NOFOLLOW`, modo `0600`, y el path absoluto UTF-8 codificado en Base64 como identificador `t=s`. El receptor debe validar contra la ruta privada real de Termux, no confiar en el path recibido ni seguir symlinks. MPV conserva y elimina su archivo en teardown; el receptor no debe borrarlo por cuadro. La implementación exacta requiere una PR/paquete de MPV en `termux-pacman/termux-packages` (o un fork de receta MPV fijado y reproducible) además del cambio del emulador.

Esto **no sería compatibilidad genérica con el medio POSIX `t=s` de Kitty**: otros clientes enviarán nombres para `shm_open`, que Android no puede resolver. Debe quedar etiquetado y negociado/documentado como modo de transporte emparejado MPV-Termux. Hasta que exista y pase prueba de extremo a extremo en el Android instalado, `--vo-kitty-use-shm=yes` de MPV stock seguirá fallando; el fallback stock es `--vo-kitty-use-shm=no`, que transporta Base64 por PTY y puede resultar lento.

## Hipótesis y trabajo pendiente

- No se construyó MPV completo ni se leyó `meson-logs/meson-log.txt`; la detección se deduce del test de Meson y del header/compilador NDK comprobados. Un build de receta y una inspección de `mpv --no-config --vo=help` / `mpv --no-config --list-options` en Android deben cerrar la verificación del artefacto.
- No hay una reproducción del problema de selección de vídeo ni el archivo de prueba/config del usuario en este checkout. Las opciones de su comando cambian variables distintas; no debe atribuirse el fallo inicial al modo SHM sin aislarlas en su dispositivo.
- Falta fijar el commit de `termux-packages` correspondiente a la release bootstrap instalada y comprobar su binario MPV exacto. El checkout consultado es `master` en el commit anotado arriba.
- Falta diseño/revisión de seguridad del parser `t=s`, límites de tamaño, coordinación de cuadros y limpieza en cierres anormales antes de implementar el contrato emparejado.

## Fuentes fijadas

- Receta consultada: [`packages/mpv/build.sh` en `ca52db5`](https://github.com/termux-pacman/termux-packages/blob/ca52db5ef0c04c4c3045a707f2511d7ec399092a/packages/mpv/build.sh). Fija MPV `0.42.0`, descarga `https://github.com/mpv-player/mpv/archive/refs/tags/v0.42.0.tar.gz` y exige SHA-256 `bcfebbfa2b65a6d88dc97ea18117831072373e38b5785a2afb874ed4df5070dd`.
- Lógica de detección de Meson en [MPV `v0.42.0`, `meson.build`](https://github.com/mpv-player/mpv/blob/b0841e8c4d156b8403dc1876c4cbd9011eb583f3/meson.build#L1057-L1060).
- Implementación y guardas en [MPV `v0.42.0`, `video/out/vo_kitty.c`](https://github.com/mpv-player/mpv/blob/b0841e8c4d156b8403dc1876c4cbd9011eb583f3/video/out/vo_kitty.c).
- Definición de API mínima: [`termux_step_setup_variables.sh` en `ca52db5`](https://github.com/termux-pacman/termux-packages/blob/ca52db5ef0c04c4c3045a707f2511d7ec399092a/scripts/build/termux_step_setup_variables.sh).
- Declaración Bionic del soporte POSIX: [`bits/posix_limits.h` en Android Bionic](https://android.googlesource.com/platform/bionic/+/refs/heads/main/libc/include/bits/posix_limits.h). Para reproducir aquí se consultó la copia del NDK r29 `29.0.14206865` instalada en el entorno; no se fija el hash del paquete NDK en el repo APKC.
- Estado upstream de `termux-launcher`: commit fijado `67794593008a8b4e6cac1274085aaeb9347d1976`; estado del `main` remoto comprobado al auditar.
