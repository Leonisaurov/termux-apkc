# ACCEPTANCE_CRITERIA — criterios verificables

## A. Obligatorio (360×640 @ 24 FPS)

| # | Criterio | Cómo se verifica | Estado |
|---|---|---|---|
| A1 | Reproduce 15 s de vídeo en ≤ 16 s | `date` alrededor de MPV | ✅ 15,225 s |
| A2 | FPS visuales ≥ 23 | captura a mitad con número de frame incrustado | ✅ F 177 a 7,4 s ≈ 23,9 |
| A3 | Sin corrupción ni tearing visible | capturas en 3 puntos + inspección | ⚠️ capturas OK; falta repetición |
| A4 | UI responsiva durante reproducción | tocar menú/teclado y comprobar respuesta | ⚠️ no medido formalmente |
| A5 | No se congela en el frame 36 | captura después de 60 frames | ✅ F 177 |
| A6 | Sin crashes/ANR/GC catastrófico | logcat + `dumpsys gfxinfo` | ✅ sin ANR; jank 0,45 % histórico |
| A7 | APK compilada con APKC e instalable | `apksigner` + `adb install` | ✅ |

## B. Deseable (720p/1080p)

| # | Criterio | Objetivo | Estado |
|---|---|---|---|
| B1 | 720×1280@30 por `t=s` | ≥ 28 fps visuales | ✅ decode 120/120; Canvas 34 |
| B2 | 1080×1920@30 por `t=s` | ≥ 28 fps visuales | ✅ decode 120/120; Canvas 34 |
| B3 | 720p60 | ≥ 55 fps | ⚠️ Canvas 34; GLES 529 fps medido; integración pendiente |
| B4 | 1080p60 | ≥ 55 fps | ⚠️ Canvas 36; GLES 267 fps medido; integración pendiente |

## C. Robustez

| # | Criterio | Estado |
|---|---|---|
| C1 | Cliente sordo no bloquea la UI | ❌ deadlock reproducido; pendiente mitigación |
| C2 | Truncado de archivo `t=s` no produce SIGBUS | ❌ receptor no implementado |
| C3 | Ruta/uid/mode inválidos rechazados | ❌ receptor no implementado |
| C4 | Dos sesiones concurrentes no se bloquean | ⚠️ executor único; pendiente |
| C5 | Sixel no corrompe el terminal | ✅ chafa; MPV aborta en libsixel, terminal intacto |
| C6 | Rotación/redimensionado/segundo plano | ⚠️ no medido |

## D. Protocolo

| # | Criterio | Estado |
|---|---|---|
| D1 | Matriz Kitty `d/f/t/s`, `a=q/T/p/d/f/a/c` documentada | ✅ |
| D2 | `t=s` responde `ENOSYS` hasta receptor seguro | ✅ |
| D3 | Reemplazo anónimo documentado y testeado | ⚠️ implementado; falta test |
| D4 | Base64 tabla pasa tests de padding | ⚠️ implementado; falta test JVM |

## E. Entrega

| # | Criterio | Estado |
|---|---|---|
| E1 | Handoff de 23 documentos con datos | ✅ (en curso) |
| E2 | Prompt del segundo agente listo | ⏳ |
| E3 | Checkout en `Develop/Android/termux-apkc/research/` | ⏳ |
| E4 | Commits locales, sin push | ⏳ |
| E5 | Manifiesto de licencias | ✅ |

## Regla de bloqueo

Si un criterio no se puede cumplir por hardware, permisos o herramienta, se
documenta el bloqueo con el comando que lo intentó y la alternativa probada.
No se marca ✅ sin evidencia.
