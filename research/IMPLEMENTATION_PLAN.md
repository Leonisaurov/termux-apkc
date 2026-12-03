# IMPLEMENTATION_PLAN — secuencia para el segundo agente

Cada paso tiene un `## Done` verificable. No avanzar si el paso anterior no
está verde en el dispositivo.

## Fase A — Consolidar lo medido (1–2 días)

1. **Aplicar el parche** `kitty-transport-optimizations.patch` en
   `prepare.py` después de los parches existentes.
2. Añadir tests JVM:
   - decodificador Base64: longitudes 0–4, padding, espacios, inválido;
   - reemplazo anónimo: dos `a=T` sin `i` en la misma celda → 1 colocación;
   - cola/slice: 1 MiB de salida no pierde bytes;
   - dos sesiones con imágenes.
3. Recompilar APK con APKC y verificar firma.

**Done:** `apkc build` OK; tests verdes; APK instala; MPV 360p24 ≥ 23 fps
visuales medidos por captura.

## Fase B — Robusteza del terminal (2–3 días)

1. `TerminalSession.write` no bloqueante en el hilo principal (timeout/cola
   acotada).
2. Presupuesto global de decode + scheduler justo por sesión.
3. Test de deadlock: cliente que no lee stdin; el terminal debe seguir vivo.
4. Limitar `decodeBytesInFlight` a proceso, no por sesión.

**Done:** test de cliente sordo pasa sin congelar la UI; dos sesiones no se
bloquean entre sí; Perfetto/atrace sin picos > 50 ms en el hilo principal
durante 60 s de vídeo.

## Fase C — `t=s` archivo privado (3–5 días)

1. Receptor en `KittyGraphicsProtocol`:
   - validación de ruta canónica bajo `$TMPDIR`;
   - `O_NOFOLLOW`, `fstat`, uid/mode/tamaño;
   - `read`/`pread`, sin `mmap` del archivo del cliente;
   - ventana `O`/`S`, límites.
2. Productor MPV emparejado (parche `vo_kitty.c`): archivo por VO, `ftruncate`
   una vez, `t=s` con ruta Base64, limpieza al cerrar.
3. Empaquetar `mpv-kitty-next` con pacman; probar upgrade/rollback.
4. Pruebas adversarias de `SECURITY.md`.

**Done:** 360p24, 720p30 y 1080p30 con `t=s`; sin SIGBUS con truncado
deliberado; CPU del terminal < 40 % de un core a 720p30; capturas con números
de frame correctos.

## Fase D — vsync Canvas; GLES sólo para 1080p60 único / 4K (5–8 días)

Medición A4: el bucle `Choreographer` "último frame gana" en Canvas da 60 fps de
presentación a 720p60 y 56–60 a 1080p60. **No integrar GLES para composición.**

1. Integrar el bucle vsync en la rama final (ya existe en `feat/gles-renderer`).
2. 720p30/1080p30/720p60: Canvas + vsync; no GLES.
3. 1080p60: los frames únicos quedan en 47–54 por el decodificador
   (`read 4,2 + ARGB 7,2 + Bitmap 4,4 ms`). Para ≥55 únicos:
   - opción A: GLES RGB24 directo (`glTexSubImage2D`, 3,74 ms/frame), sin
     `rawPixelsToArgb`/Bitmap; o
   - opción B: conversión NEON/paralela y `copyPixelsFromBuffer`; medir antes.
4. Si se integra GLES, alimentarlo por el bucle vsync, no por
   `postTerminalUpdate`; `TextureView`, clip de celdas, teclado/paneles, ack
   tras presentar.
5. AHB/EGLImage sólo para zero-copy/4K.

**Done:** 720p60 ≥55 con captura; 1080p60 ≥55 únicos si se elige A/B; sin
regresión de texto; fallback Canvas.

## Fase E — MediaCodec (opcional, 3–5 días)

1. Habilitar `-Dandroid-media-ndk` en una receta experimental.
2. Medir decodificación CPU vs MediaCodec con `vo=null` y con `vo=kitty`.
3. Si hay readback a CPU, cuantificarlo; no adoptar si empeora.
4. Ruta AHB sólo con extensión negociada.

**Done:** comparación medida; decisión documentada; sin cambiar el default si
no hay mejora.

## Fase F — Sixel/iTerm2 y compatibilidad (3–4 días)

1. Reproducir la corrupción Sixel con un productor controlado y capturas.
2. Arreglar bandas/resize/cursor/alt-screen; tests de datos incompletos.
3. Probar `timg`, `chafa`, `notcurses`, `yazi`, `tmux`, SSH.
4. Matriz de compatibilidad y límites.

**Done:** Sixel no deja el terminal corrupto; las apps de la lista funcionan o
están documentadas con su limitación.

## Fase G — Benchmarks y cierre (2–3 días)

1. Matriz completa con 3 repeticiones, térmica controlada, CSV/JSON.
2. Perfetto/atrace, CPU, PSS, GC, fds, temperatura.
3. Actualizar `handoff/` y `AGENT_PROMPT.md`.
4. Commit local; no push sin autorización.

**Done:** resultados reproducibles; criterios de `ACCEPTANCE_CRITERIA.md`
cumplidos o bloqueo documentado.

## Orden y dependencias

```
A → B → C → F
A → D (en paralelo con C)
C → E (sólo si C deja CPU alta)
B,D → G
```

## Reanudación tras interrupción

1. Leer `STATUS.md`, `TASKS.md`, `DECISIONS.md`, `CHANGELOG.md`.
2. `git -C ~/Develop/Android/termux-apkc status -sb` y `git log -5`.
3. Revisar `builds/MANIFEST.md` y el último APK instalado
   (`adb shell dumpsys package com.termux | grep versionName`).
4. Reanudar en el primer `[ ]` de `TASKS.md` cuya dependencia esté `[x]`.
