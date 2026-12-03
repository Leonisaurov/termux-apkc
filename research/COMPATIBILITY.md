# COMPATIBILITY — aplicaciones y escenarios

## Estado en el dispositivo (2026-12-02)

| Aplicación / escenario | Estado | Nota |
|---|---|---|
| MPV `vo=kitty` 360p24 | ✅ medido | 24,45 fps throughput; 15,225 s real-time |
| MPV `vo=null` | ✅ | techo de decode: 360 frames en 0,588 s |
| MPV `vo=sixel` | ❌ aborta | SIGABRT en `vo_sixel.c:464` (libsixel), terminal intacto |
| `timg` | ⏳ pendiente | instalar por pacman |
| `chafa` Sixel | ✅ | imagen correcta, prompt restaurado |
| `chafa` iTerm2 | ❌ | envía TIFF; Android no lo decodifica |
| iTerm2 con PNG manual | ✅ | `OSC 1337;File=inline=1` renderiza |
| `notcurses` | ⏳ pendiente | requiere compilación/paquete |
| `yazi` | ⏳ pendiente | preview de imágenes |
| `kitten icat` | ⏳ | no instalado; `t=f` soportado |
| tmux / screen | ⏳ | passthrough DCS |
| SSH | ⏳ | SHM local no aplica en remoto |
| Varias sesiones | ⚠️ | executor único; no medido |
| Paneles | ⚠️ | funcional en smoke test; no con vídeo |
| Rotación | ⏳ | no medido |
| Segundo plano / reanudar | ⏳ | no medido |
| Scrollback con imágenes | ⚠️ | colocaciones ancladas a filas |

## Matriz de protocolos

| Protocolo | Parser | Render | Límite | Estado |
|---|---|---|---|---|
| Kitty | ✅ Tier-1 | Canvas | 32 MiB display | ✅ 360p24 |
| Sixel | ✅ bandas | Canvas | bitmap 100 px holgura | ⚠️ sin probar |
| iTerm2 | ✅ OSC 1337 | Canvas | 16 MiB | ⚠️ sin probar |
| Unicode/tct | ✅ | texto | — | ✅ (no objetivo) |

## Qué falta para declarar compatibilidad “generalista”

1. Probar al menos `timg` y `chafa` con Sixel y Kitty.
2. Reproducir y corregir la corrupción Sixel (cursor/alt-screen/restauración).
3. Probar `tmux` con passthrough (DCS) y SSH (sin SHM remoto).
4. Medir dos sesiones simultáneas y cambio de sesión con vídeo.
5. Probar rotación y redimensionado durante reproducción.
6. Verificar que el reemplazo anónimo no rompe `chafa`/`timg` (usan `t=f` o
   `a=T` con id según el caso).

## Criterio

No se declara “compatible” por funcionar con un vídeo concreto. Cada fila debe
tener comando, captura y resultado. Las filas ⏳ son deuda explícita.
