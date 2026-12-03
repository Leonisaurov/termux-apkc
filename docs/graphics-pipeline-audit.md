# Graphics pipeline audit (initial)

This note records source-level findings for the Kitty image pipeline in the
`termux-launcher` revision pinned by this repository. It is an audit, not a
performance result: no device-side FPS, latency, CPU, GPU, memory, or GC
benchmark was run for this pass.

## Source identity

- `UPSTREAMS.lock` pins `PickleHik3/termux-launcher` at
  `67794593008a8b4e6cac1274085aaeb9347d1976`.
- The upstream `main`/`HEAD` ref was checked during this audit and resolved to
  the same commit.
- The application enables Android hardware acceleration in its manifest.
- `patches/graphics-overhead.patch` already batches streamed Base64 decoding
  output and reuses bitmap source rectangles in the renderer. Keep this patch
  applied when regenerating sources.

## Confirmed source-level costs

1. `KittyGraphicsProtocol.PNG_DECODER` is a process-wide, single-thread executor
   created with `Executors.newSingleThreadExecutor`. Its work queue is
   unbounded. It serializes PNG/raw pixel decodes, image-frame composition, and
   other image work from every terminal session, so one expensive task can
   delay unrelated panes and animation work.
2. `decodeBytesInFlight` is an instance field on `KittyGraphicsProtocol`, hence
   its 16 MiB admission limit applies per terminal session. It does not form a
   process-wide cap for the static executor's queue. `KittyImageStore` does
   have a process-wide budget for animation frame storage; that budget does not
   bound pending decode tasks or their captured input arrays.
3. `dispatchCompleted()` calls `ByteArrayOutputStream.toByteArray()` for every
   completed upload. This makes a full-size copy of the transmitted bytes
   before the PNG/raw path or file path is dispatched.
4. Raw RGB/RGBA input is converted by `rawPixelsToArgb()` into a full-frame
   `int[]`, then passed to `Bitmap.createBitmap(int[], ...)`, which creates the
   bitmap backing storage. The temporary array remains live through bitmap
   construction. Exact native copy behavior should be confirmed with Android
   profiling before estimating bandwidth savings.
5. Animation frame ingestion decodes PNG to a bitmap and copies it into an
   `int[]` with `getPixels()`, or converts raw data to an `int[]`. Composition
   allocates another full-size canvas `int[]`, copies any base bitmap into it,
   composites the incoming frame, and creates a new bitmap. These operations
   share the same serial decoder worker.
6. Normal display decode already runs off the terminal-update thread and the
   placement references that decoded bitmap directly. Do not add another
   display-sized copy or move `TerminalEmulator` state changes into the worker.

At 360x640 RGBA and 24 frames per second, the raw input alone is 921,600 bytes
per frame and 22,118,400 bytes per second (about 21.1 MiB/s), before counting
conversion arrays, bitmap storage, upload copies, or rendering/GPU traffic.
This is arithmetic from dimensions, not a measured rate.

## Safe next experiments

- Add a process-wide byte reservation for accepted decode work and a bounded,
  fair per-session scheduler. Reserve before enqueueing, release on every
  completion/cancel path, and reject with a protocol error rather than blocking
  the terminal-update thread. Preserve each session's layer-step order and
  generation checks. Tests should cover simultaneous sessions, queue
  saturation, cancellation, and a large frame followed by a small frame.
- Profile raw RGB/RGBA conversion on Android before changing its representation.
  A direct `ByteBuffer` is not automatically compatible with Android's native
  ARGB_8888 pixel layout; any shortcut must be verified for channel order,
  alpha, row stride, and lifetime.
- Measure frame composition separately. If a mutable bitmap/Canvas path is
  evaluated, it must not mutate a bitmap still referenced by the renderer or a
  stored frame; a generation or ownership handoff is required.
- Use Perfetto/Android Studio to record queue wait, decode, conversion,
  composition, terminal-update posting, render duration, missed frames, and GC
  for reproducible 360p24, 480p30, 720p30/60, and 1080p30/60 inputs. Capture
  both one-session and concurrent-session runs. Keep device and emulator
  results separate.

No scheduler, buffer-pool, or bitmap-reuse change is included here because the
current protocol relies on ordered layer updates and explicit bitmap ownership;
changing those without saturation and lifetime tests would risk rendering
stale pixels or corrupting concurrent sessions.
