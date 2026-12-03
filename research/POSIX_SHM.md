# POSIX_SHM — transporte de píxeles en Android sin root

## Hechos del dispositivo

- `shm_open`/`shm_unlink` **no existen** en Bionic (probado API 24, 26, 30,
  33, 35; error de compilación y `dlsym=0` en runtime).
- SysV `shmget` devuelve **ENOSYS**.
- `memfd_create` + `F_ADD_SEALS` funciona, incluso desde uid shell.
- `ASharedMemory_create` funciona; `ftruncate` sobre su fd devuelve **EINVAL**.
- `SCM_RIGHTS` + `MSG_CMSG_CLOEXEC` funciona.
- `AHardwareBuffer` funciona y se puede transferir por socket.
- `/dev/ashmem` está denegado sin root.

## Matriz medida (procesos separados, 40 frames, 3 corridas)

| Transporte | 360p | 720p | 1080p | Copias por frame |
|---|---|---|---|---|
| Base64 socket | 90,7 MB/s | 94,2 | 93,2 | 2 (encode+decode) + pipe |
| Archivo + `mmap` | 132,1 | 132,8 | 205,3 | 1 escritura + 1 lectura (mapeada) |
| `memfd` + `SCM_RIGHTS` | 214,0 | 239,6 | 222,5 | 1 escritura + 1 lectura (mapeada) + fd |
| Anillo `memfd` 3 slots | 364–448 | 480–499 | 502–515 | 1 escritura + 1 lectura, sin fd/frame |
| Anillo `ASharedMemory` | 333–358 | 470–481 | 510–511 | igual; tamaño fijo, API ≥ 26 |

Latencia p50 del anillo: 2,2 ms (360p), 8,8 ms (720p), 19,9 ms (1080p).
Con consumidor lento (5 ms/frame) no hubo corrupción: el productor espera.

## Comparación con lo que necesita el vídeo

| Perfil | RGB/s | Base64/s | ¿Base64 socket? | ¿Anillo? |
|---|---|---|---|---|
| 360p24 | 16,6 MB/s | 22,1 MB/s | ✅ | ✅ |
| 720p30 | 82,9 MB/s | 110,6 MB/s | ❌ | ✅ |
| 720p60 | 165,9 MB/s | 221,2 MB/s | ❌ | ✅ |
| 1080p30 | 186,2 MB/s | 248,3 MB/s | ❌ | ✅ (cerca del techo) |
| 1080p60 | 373,2 MB/s | 497,6 MB/s | ❌ | ⚠️ en el límite |

El Terminal Base64/PTY real está muy por debajo del socket (21 MB/s medidos),
porque el coste es el handoff lector→hilo principal, no el `write()`.

## Opciones y veredicto

### A. `t=s` con archivo privado (compatible con Kitty estándar redefinido)

MPV crea un archivo en `$TMPDIR`, lo mapea y escribe los frames; envía
`t=s` con la **ruta** en Base64. El terminal:

1. Decodifica la ruta y exige que sea absoluta y esté bajo el `$TMPDIR`
   canónico de la app (`/data/data/com.termux/files/usr/tmp/`).
2. `open(O_RDONLY|O_CLOEXEC|O_NOFOLLOW)`.
3. `fstat`: archivo regular, uid de la app, sin bits de grupo/otros, tamaño
   esperado.
4. `read()`/`pread()` del frame; **no** `mmap` del archivo del productor, para
   que un truncado produzca short read y no SIGBUS (política de kitty).
5. Ventana `O`/`S` validada sin overflow; límite 16/32 MiB.
6. No borrar el archivo por frame; MPV lo reutiliza y lo elimina al cerrar.

Ventaja: no requiere broker ni descriptor; funciona con la semántica de
`t=s` sólo cambiando “nombre POSIX” por “ruta privada”. Inconveniente: sigue
habiendo una copia de página y validación por frame; el PTY lleva ~100 B.

**Es la ruta recomendada para el producto a corto plazo.**

### B. `memfd` + `SCM_RIGHTS` (extensión)

El terminal abre un socket de control (abstracto o en `$TMPDIR`) y el
productor envía el fd del frame. El terminal mapea en solo lectura y verifica
`fstat`, tamaño y sellos. Ventajas: sin nombres, sin almacenamiento,fd seguro,
zero-copy real. Inconvenientes: no es Kitty estándar; requiere negociación de
capacidades y un cliente emparejado. **Ruta de máximo rendimiento.**

### C. Broker POSIX (`libwrapdroid`)

Ofrece `shm_open` real sobre `memfd` y nombres. Útil para clientes que esperan
POSIX. Auditado: no apto tal cual (ver `SECURITY.md`): doble free, UAF, sin
cuotas, sin `MSG_CMSG_CLOEXEC`, `mode` ignorado, no compila en API 24.
Sólo como referencia; una implementación propia debe ser más pequeña y
endurecida.

### D. `ASharedMemory`

Válido para regiones de tamaño fijo (ring), no para `ftruncate` posterior.
Puede usarse en un ring de 3 slots de tamaño conocido. API ≥ 26.

### E. `AHardwareBuffer`

No es transporte Kitty; es una vía GPU. Requiere importar como `EGLImage` y
componer con GLES. Sólo tiene sentido con una extensión negociada y si se
elimina el readback a CPU.

## Contrato propuesto para `t=s` (archivo)

```
ruta = $TMPDIR/.kitty-frame-<32 hex>
creación: O_CREAT|O_EXCL|O_RDWR|O_CLOEXEC|O_NOFOLLOW, 0600
tamaño: ftruncate(size) una vez; reutilizar
frame: escribir bytes, msync opcional, enviar t=s con la ruta
cierre: unlink + close
```

Receptor:

```
canonical = new File(path).getCanonicalFile()
parent == canonical TMPDIR
!isSymlink, isFile, length >= offset+size
open O_RDONLY|O_NOFOLLOW
fstat: st_uid == app uid, (st_mode & 077) == 0, S_ISREG
read exacto; si short read → EINVAL
```

Semántica:

- `shm_unlink` no aplica: el productor controla el ciclo de vida.
- El nombre puede desaparecer sin invalidar fds ya abiertos (POSIX) — con
  archivo, el equivalente es abrir antes del unlink; el receptor no debe
  depender del nombre después de abrir.
- `ftruncate` en caliente está prohibido; tamaño fijo por sesión.
- Reutilización: un archivo por producto/vo, no por frame.

## Prototipo validado: `t=s` archivo, asíncrono y con ring (2026-12-03)

Receptor de prototipo:

- Acepta `t=s` con una **ruta** bajo `$TMPDIR` (no un nombre POSIX).
- `submitSharedFile` valida ruta/tamaño en el hilo de terminal y ejecuta la
  **lectura + conversión en el hilo decodificador**.
- La admisión cuenta `expected/8`, no el tamaño completo.
- Productor con ring de 8 archivos (`KITTY_SHM_RING=8`).

Resultados medidos (`TermuxKittyPerf`, tras calentamiento):

| Perfil | Frames procesados | Coste/frame | Presentación |
|---|---|---|---|
| 720p30 | 120/120 en 4 s | ~2,3 ms | Canvas ~34 fps ✅ |
| 1080p30 | 120/120 en 4 s | ~1,9 ms | Canvas ~34 fps ✅ |
| 1080p60 | 240/240 en 4 s | ~0,65 ms | Canvas ~36 fps ❌ |

La lectura, la conversión ARGB y `Bitmap.createBitmap` suman <3 ms incluso a
1080p30; con 1080p60 caliente, <1 ms. **El transporte y el decode ya no son el
cuello**: para 60 fps el límite es la presentación Canvas (ver
`GPU_RENDERER.md`).

### Ownership con ack

Cada archivo lleva un `uint64 seq` (big-endian, `frame+1`) al inicio y un
archivo hermano `<slot>.ack` de 8 bytes mapeado por ambos procesos. El terminal
escribe el seq en el ack **después de crear el Bitmap**; el productor, antes de
reutilizar un slot, espera `ack >= frame - ring + 1`. Medido:

- 720p30, ring 8: 120/120 en 4,000 s.
- 720p60, ring 2: 240/240 en 4,000 s, sin overrun.
- `rejects=0`; el productor se bloquea si el consumidor va lento.

Conclusión: `t=s` archivo + ring + ack + Canvas sirve para 720p30/1080p30. Para
720p60/1080p60/4K hace falta GLES. Para producción faltan `O_NOFOLLOW` nativo,
fences de GPU y limpieza de archivos huérfanos.

Parche: `patches/ts-file-async-prototype.patch` (prototipo, no release).

## Pruebas pendientes

- Integrar el receptor `t=s` y medir 360p/720p/1080p con MPV emparejado.
- Comparar archivo vs memfd en el pipeline real (no sólo kernel).
- Repetir con consumidor lento y truncado deliberado.
