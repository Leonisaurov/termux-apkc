# Terminal graphics performance measurements

## What the current traces tell us

`Terminal.append` measures the complete `mEmulator.append()` call on the main
thread. It includes parser work, including Kitty and Sixel command handling;
it does not split Base64 decoding, file/memory reads, image decoding, or pixel
conversion into separate measurements. `Terminal.render` measures
`TerminalRenderer.render()` and does not measure when the GPU finishes
uploading/drawing the frame. `Terminal.scrollCache.record` and
`Terminal.scrollCache.draw` are separate scroll-cache paths. These trace slices
are useful for identifying main-thread stalls, but they are not frame-rate or
end-to-end presentation measurements by themselves.

The GitHub emulator smoke test verifies app launch, two working terminal
sessions, split-pane focus, and keyboard retention. It does not install MPV,
send Kitty/Sixel video frames, or assert that image pixels were presented. An
emulator pass therefore does not establish video performance or hardware GPU
behavior.

## Generate repeatable input clips

On a host with FFmpeg (`libx264`) and `ffprobe` installed:

```sh
bash scripts/generate-graphics-benchmark-videos.sh /tmp/termux-graphics-clips
```

The script creates six 30-second `testsrc2` H.264 clips: 360x640@24, 480x854@30,
720x1280@30/60, and 1080x1920@30/60. `manifest.tsv` records the dimensions, average
stream rate, codec, and file SHA-256 for each generated artifact. Encoder
versions can produce different compressed bytes, so compare manifest metadata
and keep the exact clip and hash with each measurement. Do not compare runs
using different source files.

## Device run protocol

1. Record device model, Android build, Termux APK commit/release, MPV and FFmpeg
   package versions, display refresh rate, battery/thermal state, and whether
   the app is in foreground. Let the device cool between runs.
2. Copy the same clip set to the device and verify hashes. Measure each clip
   first with MPV's `null` video output as a decoder/load baseline, then with
   Kitty graphics. Do at least three runs per mode and alternate mode order to
   reduce thermal/order bias.
3. Start with the user's functional command, changing one option at a time.
   Record the exact command. In particular, isolate `--no-config`, `--vid=1`,
   `--hwdec=no`, `--profile=sw-fast`, `--vo-kitty-use-shm=no`, and
   `--vo-kitty-alt-screen=no`; don't attribute a difference to shared memory
   until the other options have been tested independently.
4. Capture a Perfetto system trace filtered to the Termux process while a run is
   in progress. Inspect `Terminal.append`, `Terminal.render`, frame timeline,
   main-thread scheduling, GC, CPU frequency, and memory. Keep the trace and
   MPV log alongside the source manifest. Record dropped frames and playback
   speed from MPV's status/log output; trace slice duration alone is not FPS.
5. Verify actual output by saving screenshots at the start, middle, and end of
   playback and checking that the displayed test pattern changes. A process
   that exits successfully is not proof that frames were rendered.

Report median and worst-run frame time/drop counts, playback speed, and input
latency separately. Distinguish emulator measurements from physical devices;
only claim a target profile on the hardware that was measured. No benchmark
results are checked into this repository until they are collected on a named
device with the exact APK, source clips, and trace artifacts recorded.
