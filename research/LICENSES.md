# LICENSES — procedencia y obligaciones

## Repositorios usados

| Proyecto | Commit | Licencia | Obligación |
|---|---|---|---|
| `Leonisaurov/termux-apkc` | `1e7a3db` | GPL-3.0-only | distribuir fuente modificada bajo GPL-3.0, avisos |
| `PickleHik3/termux-launcher` | `6779459` | GPL-3.0 | idem; parches derivados GPL |
| `MadameLabs/termux-launcher` | `6f193b9` | GPL-3.0 | sólo comparación |
| `termux/termux-x11` | `85558c0` | GPL-3.0 | sólo referencia; no copiar |
| `green-green-avk/libwrapdroid` | `e91919c` | BSD-3-Clause | conservar copyright/condiciones/disclaimer |
| `termux/libandroid-shmem` | `7f0bd7e` | BSD-2-Clause | conservar aviso |
| `mpv-player/mpv` | `b0841e8` (v0.42.0) | LGPL-2.1-or-later | cambios a `vo_kitty.c` bajo LGPL si se distribuye |
| `kovidgoyal/kitty` | `a60a328` | GPL-3.0 | sólo referencia normativa |
| Termux bootstrap/pacman | release 2026.11.29 | GPL-3.0 y otras | conservar avisos del bootstrap |

## Uso concreto

- **Código copiado**: ninguno de kitty, termux-x11 ni libwrapdroid. Las
  reimplementaciones (tabla Base64, reemplazo anónimo, receptor futuro) son
  propias, basadas en la especificación y en la lectura del código.
- **Conceptos reutilizados**: broker memfd+SCM_RIGHTS (libwrapdroid), política
  de cuota/evicción (kitty), swapchain de texto (mpv), AHB/EGLImage
  (termux-x11).
- **Parche de MPV**: si se distribuye un binario de MPV modificado, el parche a
  `vo_kitty.c` debe publicarse bajo LGPL-2.1-or-later y conservar avisos. La
  combinación con GPL-3.0 del resto del paquete debe revisarse antes de
  publicar.

## Atribuciones a incluir

```
Termux — GPL-3.0 — https://github.com/termux/termux-app
Termux Launcher — GPL-3.0 — https://github.com/PickleHik3/termux-launcher
libwrapdroid — BSD-3-Clause — Copyright (c) 2021 Aleksandr Kiselev
libandroid-shmem — BSD-2-Clause — Copyright (c) 2013 Sergii Pylypenko,
  Copyright (c) 2017 Fredrik Fornwall
mpv — LGPL-2.1-or-later — https://github.com/mpv-player/mpv
kitty — GPL-3.0 — https://github.com/kovidgoyal/kitty
```

## Antes de publicar

1. Revisar que cada archivo copiado conserve su cabecera.
2. Añadir `THIRD_PARTY_NOTICES` al APK/paquete.
3. Publicar la fuente del parche GPL/LGPL.
4. No usar la clave de firma de Termux para releases públicos sin advertir que
   es una clave de prueba compartida.
