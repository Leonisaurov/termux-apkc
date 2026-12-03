# IMPLEMENTATION_STATUS — orquestación en curso

Fecha: 2026-12-03.

## Líneas activas

| Línea | Sesión | Worktree/rama | Alcance | Estado |
|---|---|---|---|---|
| Crítico (modo A) | `ses_dc5583ecdffevcI7azwZWUKbi4` | — | Auditar plan y composición | informe recibido; reevaluación A3/C2 en curso |
| GLES | `ses_dc5583eccffelRmc4SfFZw4b8D` | `~/Develop/Android/termux-apkc-gles` (`feat/gles-renderer`) | Overlay GLES `z>=0`, textura persistente, fallback Canvas | en curso |
| Seguridad `t=s` | `ses_dc5583ecbffeBGJr3Ic3tQlwb3` | `~/Develop/Android/termux-apkc-security` (`feat/ts-security`) | `O_NOFOLLOW`/`fstat`/`pread`, ack, límites, tests | en curso |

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

## Próximo paso del orquestador

1. Recibir informes de builders.
2. Integrar diffs en worktrees separados; revisar coherencia.
3. Pasar `critico` modo B sobre los artefactos finales.
4. Verificar en dispositivo con capturas y `atrace`.
5. Actualizar `handoff/` y el checkout definitivo.
