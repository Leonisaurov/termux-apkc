# IMPLEMENTATION_STATUS — orquestación en curso

Fecha: 2026-12-03.

## Líneas activas

| Línea | Sesión | Worktree/rama | Alcance | Estado |
|---|---|---|---|---|
| Crítico (modo A) | `ses_dc5583ecdffevcI7azwZWUKbi4` | — | Auditar plan y composición | informe recibido; reevaluación A3/C2 en curso |
| GLES/A4 | `ses_dc5583eccffelRmc4SfFZw4b8D` | `~/Develop/Android/termux-apkc-gles` (`feat/gles-renderer`) | Bucle vsync Canvas; overlay GLES no integrado | ✅ cerrado |
| Seguridad `t=s` | `ses_dc5583ecbffeBGJr3Ic3tQlwb3` | `~/Develop/Android/termux-apkc-security` (`feat/ts-security`) | `O_NOFOLLOW`/`fstat`/`pread`, ack, regresión 360p24/720p30/1080p30 | en curso (teléfono exclusivo) |

## Reglas de coordinación

- Builds de host: `scripts/build-lock.sh <cmd>` (flock).
- Tests de dispositivo: `scripts/device-lock.sh <cmd>`; un experimento a la vez.
- Sin push. Commits locales en cada worktree.
- APKC obligatorio; `APKC_DEPS_HOME=~/Develop/Research/termux-graphics-research/environment/apkc-deps-patched`.
- El `critico` no implementa; los builders no delegan.

## Condiciones de cierre (de `CRITICAL_REVIEW.md`)

1. C1/A2: `O_NOFOLLOW`/`fstat`/`pread` + symlink/FIFO/truncado.
2. C2: composición `z>=0` con captura; `z<0`/placeholder por Canvas; rotación.
3. C3: ack de presentación o timeout/neg-ack.
4. A1: presupuesto real de frames.
5. M2: tests JVM verdes.
6. A3: cerrar AHB con dato o argumento `draw`/`traversal`.

## Integración final (2026-12-03)

- Rama `feat/graphics-final` en `termux-apkc-integration`, HEAD `116f25c`.
- `t=s` seguro + vsync + 360p24; sin GLES/async/Perf.
- APK `8a21016d...`; 720p60 57,9 fps; 1080p60 únicos 44,6–46,8.
- Critico modo B en curso.

## A4 cerrado (2026-12-03)

- 720p60: 58,8–60,3 fps de acks; `traversal` 59–61.
- 1080p60: 47,5–54,2 fps de acks; `traversal` 56–60; decode 16,3 ms/frame.
- 360p24, selección, teclado, paneles y rotación verificados.
- Veredicto: Canvas+vsync; **no** overlay GLES. GLES sólo si se exige ≥55
  frames únicos a 1080p60.

## Próximo paso del orquestador

1. Recibir regresión de seguridad.
2. Crear `feat/graphics-final` combinando `ts-file-secure.patch` + vsync.
3. `critico` modo B sobre el build final.
4. Verificar en dispositivo sin solapar con otro agente.
5. Actualizar `handoff/` y el checkout definitivo.
