# Manifiesto de builds

| Variante | Commit | SHA-256 | Tamaño | Fecha | Notas |
|---|---|---|---|---|---|
| baseline | termux-apkc 1e7a3db | `3661acf045e8f6bdde82159f9a5e84dfe0fc3ab3061212e0a27b39e28b54928a` | 146.910.046 B | 2026-12-02 | APKC; 4 ABIs; firma testkey |
| optimized (research) | 1e7a3db + parche 360p24 + trazas | `94f49015f00c1c7d12ce91d5722b7308885ce07d25886081c9afd7e22654a133` | 146.911.148 B | 2026-12-02 | debuggable; cola 1 MiB/slice 256 KiB; Base64 tabla; reemplazo anónimo |
| t=s ack+perf (research) | 1e7a3db + 360p24 + t=s async + ack | `bdb8ab83e3a4f0eba18a8e2a9cf92541a04cbe052d7d457ef4bb8775f11a644e` | 146.9 MB | 2026-12-03 | Perf/ack; ring 8; prototipo |
| t=s async (research) | 1e7a3db + parche 360p24 + t=s asíncrono | `a8446ae92c90b7fa488faa67498b64eb04d6b9f56008d804120700b830e7ce01` | 146.9 MB | 2026-12-03 | debuggable; ring 8; prototipo, no release |

| final graphics (feat/graphics-final) | 116f25c | `8a21016d542fc2f7f78118c83d2fad5d5485d5ab2de8436dcf8fe2995fa26c77` | 141 MB | 2026-12-03 | secure t=s + vsync + 360p24; sin GLES |

| final graphics + 4095 (feat/graphics-final) | 116f25c + a7c9e69 | `32c3b80f672af53b9db2e9b07a791a3f20c4b5a36409a94f6694a73cb4237714` | 141 MB | 2026-12-03 | fix Base64 4095; secure t=s + vsync |

Los APK están en `builds/artifacts/`. La firma es la clave pública de prueba de
Termux; no es una clave de release confiable.
