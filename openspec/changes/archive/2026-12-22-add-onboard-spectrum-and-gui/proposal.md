# Proposal

## Why

The board currently streams raw v7 time-domain frames; spectrum FFT must run on
the STM32 for the final product so a low-power host only renders results. The
user needs a Windows 11 PySide6 desktop spectrum GUI: dual-channel spectrum,
waterfall, controls for rate/FFT/window/averaging and peak/THD readouts.

## What Changes

- Add an on-board spectrum engine in firmware: optional FFT mode (default raw
  v7 remains available) with 1024/2048/4096-point FFT, Hann/Blackman-Harris/
  flat-top windows, exponential averaging (1-64), target update rate 1-50 fps,
  DC removal, dBFS magnitude encoding and PTG-style chunks.
- Add `FORMAT RAW|SPECTRUM`, `FFT`, `WINDOW`, `AVG`, `FPS` control commands
  (refused while streaming) and extend `STATUS`/`HELLO` with analysis config.
- Add protocol v8 spectrum packets: chunked bin data (256 bins/chunk, 32-byte
  header + 16-byte spectrum header + planar uint16 dBFS/256 magnitudes per
  channel), self-describing FFT size/window/avg/frame metadata.
- Add host protocol v8 parsing, a spectrum client with chunk reassembly, and a
  PySide6 desktop GUI launched with `daq spectrum` (or module entry): connect,
  controls, CH0/CH1 spectrum overlay, dBFS grid, peak/THD markers, waterfall
  history and timestamp/status.
- Keep raw v7 streaming as selectable debug/export mode and existing tools
  (which use raw) working; add tests, docs, bench verification.

## Capabilities

### New Capabilities

- `spectrum-analysis`: on-board FFT/window/averaging engine, configuration
  commands and protocol v8 spectrum frame stream.
- `spectrum-gui`: PySide6 desktop spectrum window for Windows 11.

### Modified Capabilities

- `spectrum-streaming`: control plane adds analysis config commands; discovery
  reports active data format and analysis config; protocol v8 accepted by the
  host while v7 raw remains supported.

## Impact

- Firmware `App/Src/spectrum_analysis.c/h` new, `app.c`, `net_udp.c`,
  `ui.c`, `CMakeLists.txt` (link libm); RAM grows for FFT buffers/ring, check
  linker limit.
- Host `protocol.py`, new `spectrum_client.py`, new GUI `spectrum_window.py`/
  `spectrum_app.py`, `cli.py` entry `daq spectrum`, docs/tests.
- Bench verification with PA4 5 kHz/31.25 kHz tones at 100 kSPS and 1 MSPS;
  raw v7 regression; GUI offscreen/live smoke.
