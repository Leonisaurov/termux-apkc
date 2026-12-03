# KNOWN_ISSUES

## Bloqueantes / importantes

1. **`vid=no` en `mpv.conf`** — `mpv --vo=kitty` sólo audio. Solución:
   `--no-config` o `--vid=1`. No es un bug de Kitty.
2. **`t=s` no existe** — Bionic no tiene `shm_open`; `vo-kitty-use-shm=yes`
   falla en `preinit()`. Requiere transporte emparejado.
3. **Base64/PTY topa ~21 MB/s** — suficiente para 360p24, insuficiente para
   720p30 (83 MB/s) y 1080p30 (186 MB/s).
4. **Deadlock por PTY** — cliente que no lee stdin + terminal que escribe
   respuestas → ambos a 0 % CPU. Mitigación pendiente en `TerminalSession.write`.
5. **`t=s` archivo es sólo prototipo** — asíncrono + ring de 8 archivos
   procesa 720p30/1080p30 (120/120) y 1080p60 (240/240). El cuello a 60 fps es
   la presentación Canvas (~34–36 fps), no el decode. No tiene `O_NOFOLLOW`
   nativo, ack de consumo ni doble buffer con fences.
6. **Presupuesto de 32 MiB de colocaciones** — antes congelaba el vídeo en el
   frame ~36. Corregido con reemplazo anónimo, pero falta test JVM.

## De la auditoría de código

6. **Executor de decode único global** — serializa sesiones/animaciones; cola
   sin límite.
7. **`decodeBytesInFlight` por sesión** — no es un límite global.
8. **`toByteArray()` por frame** — copia completa; se mantiene.
9. **`t=f` síncrono** — un archivo grande en storage lento bloquea el parser.
10. **Sixel** — el parche por bandas no se probó en dispositivo; la sospecha de
    resize no se confirmó (no hay bug obvio en la lectura).
11. **`libwrapdroid`** — doble free, UAF, sin cuotas, no compila API 24.
12. **APKC + apkc-deps** — `build.sh` no aplica `patch_apkc_deps.py`; el build
    falla en host limpio.
13. **APK 146 MB** — 4 ABIs + bootstrap; cuidado con /data al 98 %.
14. **Canvas a 60 fps** — 720p60/1080p60 se quedan en ~34–36 fps; GLES medido
    a 529/267 fps, pero la integración GLES en `TerminalView` no existe aún.
15. **`t=s` con nombre POSIX** — imposible en Bionic; no intentar fingir.

## Bugs del parche (M2)

- **`streamBatch[4096]`**: 4096 no es divisible por 3; el decodificador por
  tabla puede escribir `batch[4096]` → AIOOBE. Corregir a 4095 en
  `graphics-overhead.patch` y en el árbol final; QA lo reprodujo y validó el
  fix en la copia de tests.

## Limitaciones de medición

15. Una corrida final por configuración; falta protocolo térmico completo.
16. Sin root: no `perf_event_open`, `simpleperf`, `debuggerd`, contadores GPU.
17. Las trazas son `atrace` en texto; no hay Perfetto binario.
18. El APK de investigación conserva `Trace`; el parche de producto no.

## Riesgos de compatibilidad

19. El reemplazo anónimo cambia el comportamiento de `a=T` sin `i` en la misma
    celda. Documentar en release notes.
20. `t=s` archivo es una convención propia, no Kitty genérico.
21. MPV `vo=kitty` no confirma consumo (`q=2`); el buffer puede reutilizarse
    antes de que el terminal termine de leer.
