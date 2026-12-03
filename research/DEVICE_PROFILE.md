# DEVICE_PROFILE — SM-G781U

## Identidad

| Campo | Valor |
|---|---|
| Serial ADB | `RFCNB036HWV` |
| Modelo | Samsung SM-G781U (`r8q`) |
| Android | 13 (API 33), parche 2025-10-01 |
| Kernel | 4.19.113-27223811 aarch64 |
| SoC | Qualcomm kona (Snapdragon 865) |
| CPU ABIs | arm64-v8a, armeabi-v7a, armeabi |
| GPU | Adreno 650, GLES 3.2 `V@0502.11.5` |
| Vulkan | `vulkan.adreno.so` presente |
| RAM | 5.763.080 kB (~5,5 GiB) |
| Pantalla | 1080×2400, 480 dpi, modos 60/120 Hz |
| SELinux | enforcing |
| Root | no |

## Batería y térmica

- Batería 85 % al iniciar la fase final; sin restricciones de energía aplicadas.
- `dumpsys thermalservice`: `Thermal Status: 0`; AP 29,3 °C, skin 32,1 °C.
- No se observó throttling durante las pruebas de 360p.

## Capacidades medidas (sonda propia)

Binario: `prototypes/native-probe/probe_android_ipc.c`, ejecutado como uid
shell (`/data/local/tmp`). Salida completa en
`results/device/ipc-probe.txt`.

| Capacidad | Resultado |
|---|---|
| `shm_open` / `shm_unlink` | **NO** (`dlsym=0`) |
| `memfd_create` + `F_ADD_SEALS(GROW\|SHRINK)` | **OK** |
| System V `shmget`/`shmat` | **NO** (`ENOSYS`, errno 38) |
| `/dev/ashmem` | **NO** (EACCES para uid shell) |
| `ASharedMemory_create` / `setProt` | **OK**; `ftruncate` sobre su fd **EINVAL** |
| `AHardwareBuffer_allocate` / describe / send / recv | **OK**; RGBA_8888, usage `0x143` |
| `SCM_RIGHTS` + `MSG_CMSG_CLOEXEC` | **OK**; fd recibido con CLOEXEC |
| Archivo privado + `mmap(MAP_SHARED)` 8 MiB | **OK** |
| Android Media NDK (`libmediandk.so`) | **OK** (`AMediaCodec_createDecoderByType`) |

## Implicaciones

- Cualquier implementación POSIX SHM debe construirse sobre `memfd` o archivo;
  no hay `shm_open` ni SysV nativo.
- `ASharedMemory` sirve para regiones de tamaño fijo; no para redimensionar.
- `AHardwareBuffer` permite una ruta GPU/zero-copy, pero requiere extensión
  negociada y no es Kitty estándar.
- La ausencia de root impide `perf_event_open`, `debuggerd` y contadores GPU;
  las mediciones se basan en `atrace`, `/proc`, `dumpsys` y capturas.

## Almacenamiento

`/data` al 98 % (~2,5 GB libres). Los clips 4K no se copiaron; el APK de
146 MB ocupa espacio. Limpiar `/sdcard/Download/pump-*.log` y clips tras medir.

## Nota sobre el emulador

Hay un `Droidloom` (`10.177.0.2:5555`) offline. No se usó para rendimiento;
sólo serviría para pruebas funcionales.
