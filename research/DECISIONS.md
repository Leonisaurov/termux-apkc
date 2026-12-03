# DECISIONS — registro de decisiones (ADR ligero)

Cada decisión incluye contexto, alternativas, evidencia y consecuencias. Las
decisiones se revisan si aparece evidencia nueva; no se borran.

## D001 — Compilar con una copia parcheada de apkc-deps

- **Fecha:** 2026-12-02
- **Estado:** aceptada (local, no upstream)
- **Contexto:** `sh scripts/build.sh` falla al enlazar recursos:
  `style attribute 'attr/layout' ... not found`. La causa es que AppCompat y
  Material declaran `declare-styleable name="SearchView"`; apkc-deps resuelve
  recursos por `(tipo, nombre, carpeta)` con `last-declared-wins`, descarta el
  styleable completo de AppCompat y deja huérfanas las referencias de sus
  estilos. aapt2 no admite dos `declare-styleable` con el mismo nombre
  (comprobado: `resource 'styleable/Foo' has a conflicting value`).
- **Alternativas:** (a) cambiar `resourcePrecedence` a `first-declared-wins`
  (mueve el problema a Material); (b) fusionar styleables en apkc-deps;
  (c) editar recursos generados a mano (no reproducible).
- **Decisión:** usar `scripts/patch_apkc_deps.py` del propio repo (es lo que ya
  hace el workflow de CI) sobre una copia en
  `environment/apkc-deps-patched/`, y apuntar `APKC_DEPS_HOME` allí. El parche
  fusiona los `<attr>` que faltan en el styleable ya instalado.
- **Consecuencia:** `build.sh` documentado no basta en un host limpio; hay que
  parchear apkc-deps o contribuir el arreglo upstream a
  `Leonisaurov/apkc-deps`. Registrado en `handoff/KNOWN_ISSUES.md`.

## D002 — `memfd` + extensión negociada para el transporte de vídeo; archivo mapeado para Kitty estándar

- **Fecha:** 2026-12-02
- **Estado:** propuesta, pendiente de prototipo y medición
- **Contexto:** el dispositivo confirma que `shm_open` no existe, que
  `memfd_create`+sellos funciona y que `SCM_RIGHTS` funciona. Kitty `t=s`
  transporta un nombre POSIX, no un descriptor.
- **Alternativas:**
  1. Implementar `shm_open`/`shm_unlink` con memfd y un broker (libwrapdroid):
     compatible con clientes que esperan POSIX, pero requiere broker vivo,
     nombres y semántica de `unlink`; más superficie y latencia por operación.
  2. Archivo privado + `mmap(MAP_SHARED)` (implementación tipo
     termux-packages/python): compatible con `t=s` si se redefine el nombre como
     ruta, sin broker; paga page cache y almacenamiento.
  3. Extensión propia: descriptor por `SCM_RIGHTS` a un socket de control
     (JNI), con memfd sellado; zero-copy real pero no es Kitty estándar.
- **Decisión provisional:** investigar las tres; para compatibilidad estricta,
  archivo mapeado con validación; para rendimiento máximo, extensión
  descriptor-based negociada con `a=q`/capacidades. No modificar en silencio la
  semántica estándar. La decisión final se toma con benchmarks (ver
  `handoff/POSIX_SHM.md`).

## D003 — No sustituir el motor de terminal ni integrar Ghostty

- **Fecha:** 2026-12-02
- **Estado:** aceptada (restricción del proyecto)
- **Contexto:** el objetivo es mejorar Termux, conservando funcionalidades.
- **Decisión:** Ghostty y otros motores se usan sólo como referencia conceptual.
  Se conserva el emulador Java de Termux y se optimizan sus rutas.

## D004 — Mantener `t=s` como error explícito hasta que exista contrato seguro

- **Fecha:** 2026-12-02
- **Estado:** aceptada
- **Contexto:** el motor actual responde ENOSYS a `t=s`.
- **Decisión:** no aceptar nombres/rutas arbitrarias ni mapear archivos sin
  validación. La implementación futura debe validar ruta canónica, propietario,
  `O_NOFOLLOW`, `fstat`, tamaño y rango. Documentado en `handoff/SECURITY.md`.

## D005 — Un solo dispositivo, una medición a la vez

- **Fecha:** 2026-12-02
- **Estado:** aceptada
- **Contexto:** el teléfono es el oráculo de rendimiento y se calienta.
- **Decisión:** cola de dispositivo (`scripts/device-lock.sh`) y protocolo de
  enfriamiento; los emuladores sólo valen para función, no para FPS.

## D006 — Clips sintéticos con número de fotograma incorporado

- **Fecha:** 2026-12-02
- **Estado:** aceptada
- **Contexto:** hace falta detectar duplicados, pérdidas y reordenación sin
  vídeos personales.
- **Decisión:** `scripts/generate-test-videos.sh` genera H.264 con `drawtext`
  de `frame_num`, timestamp y una barra móvil; el manifest guarda SHA-256.

## D007 — Cola PTY de 1 MiB y slice de 256 KiB

- **Fecha:** 2026-12-02
- **Estado:** aceptada y medida
- **Contexto:** con 64 KiB de cola y 16 KiB de slice, cada frame de 921 KiB
  exigía ~58 handoffs lector→hilo principal; el consumo quedaba en ~4 MB/s
  (4,5 fps a 360p24).
- **Decisión:** `PROCESS_OUTPUT_QUEUE_BYTES = 1 MiB`,
  `DRAIN_SLICE_BYTES = 256 KiB`, manteniendo `DRAIN_BUDGET_NANOS = 4 ms`.
- **Evidencia:** pump 360p: 4,58 → 25,05 fps; MPV 60 frames: 24,45 fps;
  reproducción real 15,225 s. Con 100 ms de budget se llegó a 53 fps, pero se
  descarta por riesgo de jank.
- **Consecuencia:** +1,25 MiB de memoria por sesión; revisar con muchas
  sesiones. No subir el budget sin medir responsividad.

## D008 — Reemplazo de `a=T` anónimo en el mismo anclaje

- **Fecha:** 2026-12-02
- **Estado:** aceptada y medida
- **Contexto:** MPV envía un `a=T` sin `i=` por frame en la misma celda. El
  presupuesto de 32 MiB (921.600 B/frame → 36 frames) hacía que el frame 37 se
  rechazara; la imagen quedaba congelada en el 35 aunque MPV siguiera.
- **Decisión:** al colocar un `a=T` sin id, eliminar las colocaciones anónimas
  previas en la misma celda antes de añadir la nueva.
- **Evidencia:** pump 120 frames: 27,35 fps y último frame visible; MPV real:
  F 177 a los 7,4 s (≈23,9 fps visuales), 15,225 s para 15 s.
- **Consecuencia:** cambia la semántica de apilar imágenes anónimas en la misma
  celda; documentar. No afecta a `a=p`, `i=` ni placeholders.
