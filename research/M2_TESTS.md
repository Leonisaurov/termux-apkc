# M2 — tests JVM del código parcheado

Fecha: 2026-12-03. Runner: Gradle wrapper del upstream
`termux-launcher` @ `6779459`; JDK 21.0.13; SDK
`/home/leonisauro/opt/android-sdk`. Copia aislada:
`~/Develop/Android/termux-tests`; no se tocó `sources/termux-launcher`.

## Comando y resultado

```sh
cd ~/Develop/Android/termux-tests
tcr -c 4 -m 5G -r 200M -t 2h ./gradlew :terminal-emulator:testDebugUnitTest --no-daemon
```

Salida final real:

```
> Task :terminal-emulator:testDebugUnitTest
...
BUILD SUCCESSFUL in 22s
15 actionable tasks: 2 executed, 13 up-to-date
```

## Fallos reales encontrados

1. **`streamBatch = new byte[4096]`** (`graphics-overhead.patch`,
   `KittyGraphicsProtocol.java:177`): 4096 no es divisible por 3. El
   decodificador por tabla escribe 3 bytes por grupo de 4 chars y puede
   escribir `batch[4096]` → `ArrayIndexOutOfBoundsException`.
   - Reproducido por `testUnchunkedTransmissionFarBeyondTheOldApcCeilingIsAcceptedWhole`.
   - Arreglo: `new byte[4095]` (múltiplo de 3). Aplicado en el árbol de tests
     **y** en producción (`a7c9e69`); re-verificado en dispositivo.
2. **Suposiciones de `SessionOutputDrainTest`**: las líneas `L%05d` medían 8 B;
   con la cola de 1 MiB y el slice de 256 KiB cambiaron. Ajustadas a `%06d` y
   helper de cola; añadido `aFullMebibyteSurvivesConsecutiveSlicesWithoutLosingBytes`.
3. **Expectativas `t=s`**: los tests esperaban `ENOSYS`; ahora `t=s` se acepta
   como ruta y en JVM responde `ENOSYS:O_NOFOLLOW unavailable`. Ajustados y
   renombrados.

## Tests añadidos

`KittyTransportPatchTest`:

- longitudes 0–8 mod 4, con/sin padding;
- espacios, payload inválido, cuádruple corto;
- frontera del lote (1366 quads, 4098 bytes);
- límite de 16 MiB con un solo `ENOSPC`;
- reemplazo anónimo `a=T` sin `i=` dos veces en la misma celda → 1 colocación;
- gate/path-filter de `t=s` (`Os` no testeable en JVM: `isAvailable`,
  `read`, `writeAck`, `isUnderTermuxTmp`).

## Estado

- Tests JVM: ✅ `BUILD SUCCESSFUL` con el fix 4095.
- Producción: ✅ `a7c9e69` aplica 4095 en `graphics-overhead.patch` y `src`;
  re-verificado en dispositivo (360p24 15,2–16,0 s, `AIOOBE/FATAL=0`,
  720p30 120/120, 720p60 58,2 fps).
- El bug era del parche, no preexistente; queda cerrado.
- La copia `termux-tests` no se commiteó (no es el árbol de producto).
