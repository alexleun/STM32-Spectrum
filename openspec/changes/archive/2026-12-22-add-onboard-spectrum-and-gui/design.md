# Design

## Context

Firmware currently streams raw v7 blocks through Net_SendBlock; host has
PySide6/pyqtgraph GUI framework from the DAQ baseline. User selected Windows 11
PySide6 GUI, 4096-point FFT default, Hann window, 10-20 fps (15 default),
keep raw v7 selectable. Board is at 216 MHz / 27 MHz ADC; 1 MSPS proven.

## Firmware analyzer

- New `App/Src/spectrum_analysis.c` + `App/Inc/spectrum_analysis.h`:
  - Config: format RAW/SPECTRUM (default RAW), fft size 4096 default, window
    HANN default, avg 4 default, fps 15 default.
  - Feed blocks from the existing 256-frame ring in App_Loop when format is
    SPECTRUM and streaming. Accumulate both channels into uint16 window buffers;
    skip `(decim-1)*N` samples where `decim = ceil(rate / (N * fps))`; subtract
    per-channel DC mean; window; run a custom in-place radix-2 float FFT with
    twiddle table (4096 complex/2 = 2048 entries); magnitudes normalized by
    window sum (2x for non-DC/Nyquist bins), dBFS vs 2048; exponential averaging
    in linear amplitude; encode `(dB + 120) * 256` clamped uint16.
  - The analyzer is an incremental state machine advanced by
    `SpectrumAnalysis_Service()` from `App_Loop()`: each call does one bounded
    slice (one FFT stage, or 128 magnitude bins) so the 1 MSPS 64-block ring
    keeps draining. A synchronous 4096-point FFT stalled the loop >16 ms and
    caused 253 drops at 1 MSPS; the incremental version gives 0 drops.
  - Bins = N/2 + 1 (513/1025/2049). Output SpectrumFrame with metadata
    (rate, fft_size, window, avg, frame_seq, sync_tick, timestamp). Samples that
    arrive while the previous FFT job is finishing are intentionally skipped
    (window decimation continues to count down).
  - RAM: ring 64 (~66 KiB) + input buffers 16 KiB + FFT complex 32 KiB + avg
    16 KiB + output frame 8 KiB + window 16 KiB ≈ +90 KiB; measured build total
    RAM 213,712 B (65.22% of 320 KiB) and FLASH 79,648 B (1 MB).
- Protocol v8 chunks: payload 16-byte spectrum header
  `<HHHHHHI` (`bin_start, bin_count, total_bins, fft_size, window, avg,
  frame_seq`) + planar CH0 then CH1 uint16 magnitudes; up to 256 bins/chunk
  → payload ≤1040 B, datagram ≤1072 B; header `version=8, channels=2,
  frames=total_bins, sample_rate_hz, payload_bytes, sync_tick, sequence`.
  Send chunks synchronously from App_Loop after a frame is ready.
- Control: `FORMAT`, `FFT`, `WINDOW`, `AVG`, `FPS`; all refused while
  streaming; `RATE` same. `HELLO` proto=8 when spectrum else 7; `STATUS` adds
  fields. Serial CLI gets same commands. Default RAW keeps existing v7 tools
  and verification unchanged; GUI switches to SPECTRUM.

## Host protocol/client/GUI

- `protocol.py`: accept versions 1-8; v8 validation/parse into
  `SpectrumChunk` (header + spectrum metadata + planar magnitude tuples);
  `build_spectrum_packet` for tests/simulator; `DeviceInfo` optional analysis
  fields.
- `spectrum_client.py`: stdlib UDP client for v8 (control socket + data socket
  bound to data_port, receive thread, chunk reassembly keyed frame_seq/bin
  coverage, drop incomplete frames, counters, callbacks); commands for format/
  fft/window/avg/fps/rate. SpectrumFrame dataclass (rate, fft_size, window,
  avg, bins, mag_ch0/mag_ch1 as tuples of uint16 `(dBFS+120)*256`,
  timestamp/tick/frame_seq). PID lock used by GUI app, not client itself.
- GUI `gui/spectrum_window.py` + `gui/spectrum_app.py`:
  - Dark PySide6 window: top toolbar connection IP/port, Connect/Stop, sample
    rate/FFT/window/avg/fps combos, span control, log/linear axis, waterfall
    channel selector, status labels.
  - pyqtgraph PlotWidget: two curves CH0 (cyan) CH1 (orange) with checkbox
    visibility, dBFS/dBc scale, linear/log frequency via `setLogMode(x=True)`,
    span combo, legend and grid (implements the planned log axis without a
    custom AxisItem).
  - Peak/cursor readouts: find max bin excluding DC (bin0) for each channel;
    parabolic interpolation for frequency/dB; THD estimate from harmonics 2..5
    relative to fundamental; mouse cursor readout picks the nearest bin and
    shows frequency and both channel amplitudes.
  - Waterfall: `pg.ImageItem` with numpy rolling ring buffer (e.g. 100 rows ×
    bins), colormap; update via `setImage`; selection combo CH0/CH1.
  - GUI update throttled (e.g. 30 fps QTimer) from latest frame queue; worker
   /client thread only network; UI timer reads latest frames; no blocking.
  - Apply controls: if streaming, stop, send config commands, restart; show
    errors in status label/message box. On close stop stream and release PID
    lock.
  - CLI `daq spectrum` with `--board`, `--port`, `--data-port`, `--smoke`
    offscreen support; module `__main__`.
- Tests: v8 fixture round-trip/rejections; chunk reassembly; synthetic frame
  peak/THD/dB; offscreen GUI construction/update/lock; existing 237 tests.
- Raw tools auto-switch a `proto=8` board to `FORMAT RAW` (after STOP) before
  capturing, so the GUI can safely leave the board in spectrum mode.

## Risks / Trade-offs

- FFT CPU/RAM on M7: resolved by incremental service (one FFT stage/128-bin
  chunk per App_Loop pass); measured 0 board drops at 1 MSPS 4096-point FFT.
- Default RAW keeps regression and tools working; GUI explicitly switches to
  SPECTRUM and leaves it there; next raw tool sends STOP + FORMAT RAW, and
  `spectrum_check.py` does the same.
- Windows 11 PySide6 target only; Raspberry Pi deferred.
- FFT float uses single-precision FPU; libm sinf/cosf/log10f/sqrtf linked.
- Chunking loss: partial spectrum frame discarded; counters visible.
- During an active FFT job, incoming samples are skipped (window decimation still
  counts down), so effective update rate never exceeds real-time CPU capacity
  and stays near the configured target (e.g. ~12-14 fps at 4096/Hann).

## Verification evidence (bench, 2026-12-22)

Build RAM 213,712 B (65.22%), FLASH 79,648 B (7.60%); flashed via SWD.
On-board v8 streams, PA4 common tone wired to A0/A1:
- 100 kSPS, 4096 Hann avg 1, 5 kHz amp 1800: peak bin 205, 4999.66 Hz,
  -1.07 dBFS vs -1.12 expected, CH0/CH1 identical, 0 drops/invalid/lost.
- 100 kSPS, 4096 Hann avg 1, 31.25 kHz: bin 1280, 31250.00 Hz, -1.14 dBFS.
- 1 MSPS, 4096 Hann avg 1, 31.25 kHz: bin 128, 31250.00 Hz, -1.13 dBFS,
  0 acq drops, 0 invalid/lost/dropped frames.
- 1 MSPS, 1024 flat-top avg 4: bin 32, 31250.00 Hz, -1.13 dBFS, 0 drops.
- 100 kSPS, 4096 Blackman-Harris avg 8: 31250.00 Hz, -1.17 dBFS, 0 drops.
- Measured update rate: 12.11 fps (100 kSPS, 4096), 14.31 fps (1 MSPS, 4096),
  12.23 fps (100 kSPS, 2048).
- Raw v7 regression: 391.0 pps, 100.07-100.11 kSPS/ch, 0 invalid/lost,
  correlation 1.0000, skew +0.0003 us, PASS; raw tools auto-switched proto=8
  board to raw and reported 0 invalid/lost.
- PySide6 GUI offscreen live smoke (5 s): rc 0, no traceback, connected and
  configured FORMAT SPECTRUM/4096/Hann/avg 4/fps 15, stream stopped on close,
  lock released, 0 board drops.
- Serial COM6 CLI: format/fft/window/avg/fps report, set, invalid rejection and
  detailed STATUS analysis line verified; restored RAW/4096/Hann/avg 4/fps 15.
- Host pytest: 253 passed. OpenSpec change/spec validation strict clean.
