# SECURITY — superficies y reglas

## Principios

- Sin root, sin desactivar SELinux, sin bootloader.
- El terminal no debe mapear ni leer rutas arbitrarias enviadas por un cliente.
- Un cliente defectuoso o malicioso no debe tumbar, bloquear ni corromper el
  terminal.
- Toda extensión de transporte debe ser explícita y negociada, nunca silenciosa.

## `t=s` (memoria compartida)

### Riesgo SIGBUS

Mapear un archivo que el productor puede truncar provoca SIGBUS al leer la
página ausente. Kitty lo evita leyendo con `read()` en vez de mapear archivos
de cliente:

> “for files the data is copied rather than mmap()ed as the client is free to
> truncate the file at any time, which would cause SIGBUS”
> — `kitty/graphics.c`, `read_img_file`.

Regla: **nunca `mmap` de un archivo de cliente**. Leer con `pread`/`read` y
tratar short read como dato insuficiente. Para buffers internos inmutables sí
se puede mapear, con sellos.

### Sellos `memfd`

| Sello | Uso |
|---|---|
| `F_SEAL_SHRINK` | impide truncar por debajo; evita SIGBUS |
| `F_SEAL_GROW` | impide crecer; tamaño fijo |
| `F_SEAL_WRITE` | impide escrituras; buffer inmutable |
| `F_SEAL_FUTURE_WRITE` | bloquea escrituras futuras, permite mapeos RO |
| `F_SEAL_SEAL` | impide añadir/quitar sellos |

Comprobado en dispositivo: `memfd_create` + `F_ADD_SEALS(GROW|SHRINK)` OK.
Para vídeo reutilizable no se puede sellar WRITE; usar ring con ownership y
publicar sólo slots completos, o un `memfd` nuevo por frame sellado.

### Contrato de ruta para archivo

- Ruta canónica bajo `$TMPDIR` real de la app; comparar `getCanonicalFile()`.
- `O_RDONLY|O_CLOEXEC|O_NOFOLLOW`.
- `fstat`: `S_ISREG`, `st_uid == app uid`, `(st_mode & 077) == 0`.
- `length`, `offset`, `size` validados sin overflow; límite 16/32 MiB.
- No borrar el archivo del cliente; el productor es dueño.
- No seguir symlinks; no aceptar FIFO, device, socket.
- Limpieza: el productor borra al cerrar; el terminal no escanea directorios.

### Pruebas adversarias obligatorias

- Productor que trunca el archivo entre `fstat` y `read`.
- Tamaño/offset negativos o que desbordan `long`.
- Descriptor equivocado (FIFO, `/dev/zero`, socket).
- Cliente que se desconecta a mitad.
- Nombres reutilizados por otro proceso.
- Agotamiento de memoria/descriptores/hilos.
- Mensajes SCM_RIGHTS incompletos o con varios fds.
- `close` sin `unlink` y `unlink` sin `close`.

## libwrapdroid (auditoría)

Defectos confirmados por lectura (`audits/libwrapdroid-audit.md`):

- Doble `free` en `C_SHM_UNLINK`.
- UAF por liberar el mutex antes de usar `rec`.
- Fuga de `ref_cnt` si `sendFds` falla.
- Sin cuotas; un hilo por conexión; `listen(16)`.
- `mode` ignorado; `O_RDONLY` no respetado.
- `SO_PEERCRED` obtenido pero no verificado.
- `recvFds` sin `MSG_CMSG_CLOEXEC`.
- No compila para API 24 (`memfd_create` no declarado).

No incorporar tal cual. Si se reutiliza, corregir todo y añadir tests.

## Deadlock por PTY

Un cliente que no lee las respuestas puede llenar el buffer de entrada y
bloquear el hilo escritor; si el hilo principal escribe, se bloquea y deja de
drenar la salida. Ver `CONCURRENCY.md`. Mitigación: escritura no bloqueante en
el hilo principal y timeouts.

## Límites del terminal

- 16 MiB por transmisión; 32 MiB decodificados; 2048 B de control; 64 claves.
- 32 MiB de colocaciones no almacenadas; 32 MiB/256 imágenes de store.
- Un `a=T` anónimo reemplaza el anterior en la misma celda; no acumula.
- `t=f` sólo archivo regular; `t=t` sólo borra si marcador + tmp.

## Datos personales

No se accedió a archivos personales del teléfono. Los clips y logs viven en
`/sdcard/Download/` y `$TMPDIR`. El APK se instaló en un dispositivo sin Termux
personal; no se sobrescribió ninguna instalación del usuario.
