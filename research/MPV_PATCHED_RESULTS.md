# MPV parcheado `t=s` — resultados

Fecha: 2026-12-03. MPV `mpv-kitty 0.42.0-1` instalado en `RFCNB036HWV`;
stock `mpv 0.42.0-0` respaldado.

## CI (público, mismo repo)

- Rama: `feat/mpv-kitty-ci` en `Leonisaurov/termux-apkc`.
- Runs verdes:
  - https://github.com/Leonisaurov/termux-apkc/actions/runs/47073977790
  - https://github.com/Leonisaurov/termux-apkc/actions/runs/47077008290
- Build: `./scripts/run-docker.sh ./build-package.sh --format pacman -I -a aarch64 mpv-kitty`
  con `termux-packages` @ `ca52db5`.
- Paquete: `mpv-kitty-0.42.0-1-aarch64.pkg.tar.xz`, SHA-256
  `435a67b55182c48fa32007dc2723676421dd9ce9163b5def13ab66c391e7ef2e`.
- `.PKGINFO`: `provides=mpv=0.42.0-0`, `conflict=mpv`, `replaces=mpv`.

## Parche

`video/out/vo_kitty.c`:
- `TS_RING_SLOTS=4`.
- APC `a=T,t=s,f=24,s=W,v=H,C=1,q=2,m=0;<b64(path)>`.
- Archivo: `uint64 BE seq` + RGB24; `.ack` 8 B BE; espera `ack >= seq - ring`
  con timeout.
- `O_CREAT|O_EXCL|O_RDWR|O_CLOEXEC|O_NOFOLLOW`, `ftruncate`/`mmap` una vez.
- Limpieza de slots al destruir; `use-shm=no` intacto.

APC nativo confirmado (forzando 360×640):
`Ga=T,t=s,f=24,s=360,v=640,C=1,q=2,m=0;` +
`/data/data/com.termux/files/usr/tmp/mpv-kitty-<pid>-0`.

## Tabla nativa (VO forzado a la resolución del clip)

| Clip | `shm` | Ritmo | Tiempo | Drops IPC |
|---|---|---|---:|---:|
| 360×640@24, 13,58 s | yes | normal | 14 431 ms | 0 |
| 360×640@24 | no | normal | 14 163 ms | 0 |
| 360×640@24 | yes | untimed | 14 536 ms | 0 |
| 360×640@24 | no | untimed | 14 270 ms | 0 |
| 360×640@24 | yes | untimed+noaudio | 10 228 ms | 0 |
| 360×640@24 | no | untimed+noaudio | 10 393 ms | 0 |
| 720×1280@30, 15 s | yes | normal | 15 554 ms | 4 |
| 720×1280@30 | no | normal | 90 055 ms (timeout) | 2 |
| 1920×1080@30, 15 s | yes | normal | 16 629 ms | 30 |
| 1920×1080@30 | no | normal | 46 847 ms | 222 |

Techo decode-only (`--vo=null --no-audio --untimed`): 360p 0,42 s; 720p 1,38 s;
1080p 1,34 s. El decodificador no es el límite.

## Veredicto

- **360p:** `t=s` no mejora (diferencia dentro del ruido); el transporte no era
  el cuello. Con audio 14,4 s; sin audio/untimed 10,2 s → audio/pacing.
- **720p/1080p:** `t=s` es **decisivo**; Base64/PTY se atasca (90 s/46,8 s con
  drops) frente a 15,6/16,6 s con `t=s`.
- **Siguiente cuello:** a 720p/1080p con `t=s` y sin audio, 720p 15,7 s y 1080p
  14,0 s `--untimed`; el coste es ARGB/Bitmap/presentación del terminal, no el
  PTY.
- No adoptar GLES por defecto; primero cerrar audio/pacing a 360p.

## Rollback

```sh
pacman -R --noconfirm mpv-kitty
pacman -U --noconfirm /sdcard/Download/mpv-stock-backup/mpv-0.42.0-0-aarch64.pkg.tar.xz
```

## Evidencia

- `/home/leonisauro/Develop/Android/mpv-kitty/RESULTS2-NATIVE.md`
- capturas `2026-12-03-ts-native-*` en `mpv-kitty/results/`
- `results/mpv-ts-apc-native.bin`
