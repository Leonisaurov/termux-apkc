# Research — Termux Graphics Next Generation

Material de investigación para el subsistema gráfico de `termux-apkc`.
Origen completo: `~/Develop/Research/termux-graphics-research/`.

Punto de partida: commit `1e7a3dbdae1da14b2351ffcc73cdab78f5945419`
(`Guard sixel band allocation overflow`) de este repositorio.

## Qué contiene

| Ruta | Contenido |
|---|---|
| `AGENT_PROMPT.md` | Instrucciones para el segundo agente (empezar aquí) |
| `EXECUTIVE_SUMMARY.md` | Resultado, cifras y causas raíz |
| `BENCHMARKS.md` | Metodología y datos medidos |
| `BUILD_GUIDE.md` | Compilar con APKC (incluye el pitfall de apkc-deps) |
| `TEST_GUIDE.md` | Protocolo de pruebas en dispositivo |
| `POSIX_SHM.md` | Transportes, contrato `t=s`, límites |
| `MPV_INTEGRATION.md` | `vid=no`, SHM, receta, empaquetado |
| `KITTY_PROTOCOL.md` | Matriz y cambio de reemplazo anónimo |
| `SIXEL_ITERM2.md` | Estado y deuda |
| `GPU_RENDERER.md` | Canvas vs GLES/AHB |
| `CONCURRENCY.md` | Hilos, cola/slice, deadlock |
| `SECURITY.md` | Validación de rutas/fds y amenazas |
| `ARCHITECTURE.md` | Arquitectura seleccionada |
| `IMPLEMENTATION_PLAN.md` | Secuencia por fases |
| `ACCEPTANCE_CRITERIA.md` | Criterios verificables |
| `KNOWN_ISSUES.md` | Fallos y limitaciones |
| `COMPATIBILITY.md` | Apps y escenarios |
| `LICENSES.md` | Procedencia y obligaciones |
| `REFERENCES.md` | Enlaces y commits fijados |
| `patches/kitty-transport-optimizations.patch` | Parche de producto verificado |
| `prototypes/` | Sonda IPC, kitty pump, bench SHM (fuente C) |
| `results/` | Salidas crudas de dispositivo |
| `references/screenshots/` | Capturas del oráculo (frame incrustado) |

## Estado

360×640@24 verificado en SM-G781U: 24,45 fps de throughput, 15,225 s para
15 s, frame 177 a los 7,4 s. `t=s` con archivo asíncrono renderiza 720p y
1080p; a 720p rinde ~15 fps, así que 30 fps sigue pendiente (cuello:
decode/colocación, no transporte).

## Reglas

- No publicar, no hacer push, no abrir PR sin autorización.
- No root, no SELinux off, no bootloader.
- Un experimento de rendimiento a la vez en el teléfono.
- No sustituir Termux por otra terminal ni integrar Ghostty.
