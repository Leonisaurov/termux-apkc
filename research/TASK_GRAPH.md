# TASK_GRAPH — estado y dependencias

Leyenda: ✅ hecho · ⏳ pendiente · ⚠️ parcial · ❌ bloqueado/descartado.

## Núcleo

| ID | Tarea | Estado | Depende de | Evidencia |
|---|---|---|---|---|
| E1 | Perfilar dispositivo | ✅ | — | `DEVICE_PROFILE.md` |
| E2 | Sonda IPC/memoria | ✅ | — | `results/device/ipc-probe.txt` |
| E3 | Clonar/fijar fuentes | ✅ | — | `sources/MANIFEST.md` |
| B1 | Build APKC línea base | ✅ | E1 | `builds/baseline-build.log` |
| B2 | Instalar y arrancar | ✅ | B1 | captura `2026-12-02-baseline-launch.png` |
| B3 | Build debuggable | ✅ | B1 | `builds/debug-build.log` |
| C1 | Reproducir `vid=no` | ✅ | B2 | `mpv-probe.out` |
| C2 | Reproducir lentitud | ✅ | B2 | 76,15 s / 360 frames |
| C3 | Diagnóstico cola/slice | ✅ | C2 | 4,5→25 fps |
| C4 | Diagnóstico presupuesto 32 MiB | ✅ | C2 | frame 35 = 36×921.600 B |
| C5 | Parche producto | ✅ | C3,C4 | `kitty-transport-optimizations.patch` |
| C6 | Validar 360p24 | ✅ | C5 | 15,225 s; F 177 |
| S1 | Bench SHM nativo | ✅ | E2 | `shm-results.jsonl` |

## Memoria compartida / 720p

| ID | Tarea | Estado | Depende de |
|---|---|---|---|
| S2 | Receptor `t=s` archivo | ⏳ | C5 |
| S3 | MPV emparejado `t=s` | ⏳ | S2 |
| S4 | Paquete pacman | ⏳ | S3 |
| S5 | Pruebas adversarias `t=s` | ⏳ | S2 |
| S6 | Extensión memfd/SCM_RIGHTS | ⏳ | S2 |
| S7 | 720p30/1080p30 | ✅ decode 120/120; Canvas 34 | S3/S6 |

## Render / protocolo

| ID | Tarea | Estado | Depende de |
|---|---|---|---|
| R1 | Traza final con reemplazo | ⏳ | C5 |
| R2 | GLES RGB24 vs Canvas | ✅ (benchmark) | S7 |
| R3 | AHB/EGLImage | ⏳ (sólo 4K/zero-copy) | R2 |
| P1 | Test reemplazo anónimo | ⏳ | C5 |
| P2 | Test Base64 tabla | ⏳ | C5 |
| P3 | Sixel en dispositivo | ⏳ | B2 |
| P4 | iTerm2 multipart | ⏳ | B2 |
| P5 | timg/chafa/notcurses/yazi | ⏳ | B2 |
| P6 | tmux/SSH | ⏳ | B2 |

## Robustez

| ID | Tarea | Estado | Depende de |
|---|---|---|---|
| H1 | `write` no bloqueante | ⏳ | C5 |
| H2 | Budget global de decode | ⏳ | C5 |
| H3 | Test cliente sordo | ⏳ | H1 |
| H4 | Dos sesiones concurrentes | ⏳ | H2 |

## Cierre

| ID | Tarea | Estado |
|---|---|---|
| D1 | Handoff 23 docs | ⚠️ en curso |
| D2 | Checkout `Develop/Android` | ⏳ |
| D3 | `AGENT_PROMPT.md` | ⏳ |
| D4 | Commits locales | ⏳ |
| D5 | Repeticiones térmicas | ⏳ |

## Camino crítico

```
C5 ✅ → S2 → S3 → S7 → R2/R3 → benchmarks finales
C5 ✅ → H1/H2 → H3/H4 → release
C5 ✅ → P1/P2 → tests → release
```
