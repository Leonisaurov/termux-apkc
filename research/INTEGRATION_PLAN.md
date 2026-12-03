# INTEGRATION_PLAN — rama final

Fecha: 2026-12-03. Estado: A4 cerrado; seguridad `t=s` en regresión con el
teléfono en exclusiva.

## Ramas

| Rama | Worktree | Contenido | Estado |
|---|---|---|---|
| `main` | `~/Develop/Android/termux-apkc` | base `1e7a3db` + research | referencia |
| `feat/gles-renderer` | `~/Develop/Android/termux-apkc-gles` | bucle vsync en `TerminalView`, `t=s` async, arnés A4, prototipo GLES no integrado | ✅ A4 |
| `feat/ts-security` | `~/Develop/Android/termux-apkc-security` | `t=s` seguro (`O_NOFOLLOW`/`fstat`/`pread`), ack tras presentación, adversariales | ⏳ regresión |

## Objetivo

Una rama `feat/graphics-final` con:

1. Parche 360p24 (`kitty-transport-optimizations.patch`).
2. `t=s` seguro (`ts-file-secure.patch` + `TsSecureFile.java`), no el prototipo
   async con `RandomAccessFile`.
3. Bucle vsync "último frame gana" en `TerminalView` (A4).
4. Sin overlay GLES en el build (el prototipo queda fuera).
5. Sin logs de investigación (`A4Ack`, `A4Stage`, `TermuxTsSecure`) o tras flag.

## Orden de `prepare.py`

```
patches existentes (sixel, graphics-overhead)
  → kitty-transport-optimizations.patch
  → ts-file-secure.patch
  → stage TsSecureFile.java
  → patch_vsync_invalidate(TerminalView.java)
```

No usar `patch_ts_imports` de A4: existía para los contadores `Perf`/`A4Ack`
del prototipo async; el parche seguro no los necesita. Si se conservan logs de
diagnóstico, añadir imports explícitos y un flag.

## Conflicto esperado

Ambas ramas tocan `scripts/prepare.py`:

- A4 añade `patch_ts_imports` y `patch_vsync_invalidate`, y aplica
  `ts-file-async-prototype.patch`.
- Seguridad añade `ts-file-secure.patch` y el staging de `TsSecureFile.java`.

Resolución: partir de `feat/ts-security` (seguro) y añadir **sólo**
`patch_vsync_invalidate` + su llamada. Descartar `patch_ts_imports` y el parche
async.

## Verificación obligatoria

1. Build APKC y firma.
2. 360p24: MPV real ~15 s, captura con frame.
3. 720p30 y 1080p30 con `t=s` + ack: 120/120.
4. 720p60 con `t=s` + vsync: ≥55 fps de acks y `traversal`.
5. 1080p60: presentación 56–60; documentar frames únicos 47–54.
6. Rotación, teclado, selección, paneles y `z<0`/placeholder (Canvas).
7. Pruebas adversarias `t=s`: symlink, FIFO, truncado, `.ack` symlink.
8. Sin SIGBUS/ANR; teléfono vivo.

## Decisión pendiente

1080p60 estricto (≥55 frames únicos) requiere GLES RGB24 directo o conversión
NEON/paralela. No integrar GLES para 720p60/1080p30: Canvas+vsync cumple. Si se
opta por GLES, alimentarlo por el bucle vsync y usar `TextureView` con clip de
celdas; el prototipo no integrado está en
`~/Develop/Android/termux-apkc-gles/research/prototypes/gles-overlay/`.

## Higiene antes de release

- Quitar logs de investigación o ponerlos tras `BuildConfig.DEBUG`.
- No incluir `research/results` ni trazas en el APK.
- Commits locales; no push sin autorización.
- Actualizar `handoff/` con los resultados finales.
