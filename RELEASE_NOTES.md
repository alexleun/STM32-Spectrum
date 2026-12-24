# STM32-Spectrum — release notes (firmware 1.3.0, host 0.6.0)

Dual-channel simultaneous-sampling spectrum analyzer firmware for the
**NUCLEO-F746ZG** (STM32F746ZGT6, Cortex-M7) with on-board FFT analysis,
Ethernet/UDP raw and spectrum streams, a PA4 test-tone generator, and
Windows 11 PySide6 production/HF desktop spectrum GUIs.

## 0.6.0 — Max hold calibration and frequency-response compensation

- Added **Save Max Hold...** to save raw live max-hold traces as versioned
  `*.spectrum-response.json` calibration files (production CH0/CH1 or HF CH0).
- Added **Frequency Compensation** panel and File actions: Load Calibration,
  Clear, Enable, reference mode (Max response / Fixed level / At frequency),
  strength, offset, smoothing bins and max boost/cut clamps.
- Compensation applies to live spectrum curves, peak/cursor readouts, live
  markers/deltas, hold/average trace display and CSV export with interpolation
  to live bins, DC bypass and zero correction outside the calibrated range;
  raw frames, reference captures and waterfall logs stay unmodified.
- Compensation settings and optional embedded calibration persist in project
  files.

## 0.5.0 — Project settings, reference captures, markers and waterfall

- Added Save/Load Project (`*.spectrum-project.json`) to both GUIs, restoring
  connection address, analyzer/profile, display/range, trace, view, marker,
  channel-name and waterfall settings; loading validates the file and
  reconfigures a connected board while preserving stream state.
- Added Save/Load Reference Capture (`*.spectrum-ref.json`), Clear Reference
  and a Reference visibility toggle to overlay captured CH0/CH1 spectra (CH0
  only in the HF GUI) with metadata validation and dBFS/dBc/log-axis handling.
- Added Setup > Rename Channels for live/reference channel names (persisted in
  projects and reflected in legends/readouts/markers) and a marker-channel
  selector supporting reference-channel markers and live-vs-reference deltas.
- Added quick-access toolbar buttons for Peak marker, channel display
  enable/disable, view enable/disable and Max/Min hold, synchronized with the
  existing panel controls.
- Added configurable waterfall history duration (1–86400 s), timestamp axis,
  colour maps or **Grayscale** selection with toggleable dBFS colour legend,
  adaptive bounded history for long site-walk logging, and compressed waterfall
  log Save/Load/Clear (`*.spectrum-waterfall.json.gz`).

## 0.4.0 — HF single-channel GUI and firmware variant

- Added opt-in single-channel High-Frequency firmware variant (`build.cmd -Hf`):
  5.4 MSPS triple-interleaved default (2.7 MHz Nyquist), 3.6/4.8 MSPS dual
  fallbacks and experimental 7.2 MSPS/3.6 MHz mode.
- Added cloned `STM32-Spectrum-HF.exe` / `stm32-spectrum hf` single-channel GUI
  with CH0-only spectrum/waterfall/markers, frequency range up to Nyquist,
  `CH0 live` visibility toggle and auto Hz/kHz/MHz frequency readouts.
- Production GUI fixes: dynamic frequency spin limits, keyboard entry, in-plot
  marker label anchoring, range-limited Peak Marker, automatic Hz/kHz/MHz
  frequency formatting and selectable marker deletion (Delete marker button or
  Delete key).
- HF/trial GUI and firmware changes remain opt-in; the production board was
  restored to release firmware defaults (RAW, 100 kSPS, FFT 4096, Hann, avg 4,
  fps 15, signal generator off) after verification.

## Firmware 1.3.0

- **Acquisition:** ADC1+ADC2 regular simultaneous mode on `CH0=A0/PA3` and
  `CH1=A1/PC0`, TIM2 TRGO hardware trigger, circular DMA, 64-block drop-newest
  ring; selectable **100 / 200 / 500 kSPS and 1 MSPS** per channel at 216 MHz
  SYSCLK (15-cycle sampling ≤500 kSPS, 3-cycle sampling at 1 MSPS).
- **Raw stream (boot default):** protocol v7, 256-frame paired blocks, 32-byte
  header + 1024-byte payload, CRC-16/CCITT-FALSE, 1056-byte UDP datagram.
- **On-board spectrum analyzer (`FORMAT SPECTRUM`):**
  - 1024/2048/4096-point real FFT (default 4096), Hann / Blackman-Harris /
    flat-top windows (default Hann), DC removal, exponential linear-amplitude
    averaging 1–64 (default 4), target 1–50 fps (default 15).
  - Incremental per-loop state machine keeps the acquisition ring draining at
    1 MSPS (verified 0 board drops with 4096-point FFT).
  - Calibrated dBFS magnitudes encoded as uint16 `(dBFS + 120) * 256` clamped
    0–65535, relative to a 2048-count sine.
  - CH1-CH0 phase per bin from the complex FFTs, encoded as int16 centidegrees
    (-18000..18000), streamed as protocol v9.
- **Spectrum stream:** protocol v9 chunks (up to 192 bins/channel, 16-byte
  spectrum header + planar CH0/CH1 magnitudes + planar CH1-CH0 phase, ≤1200-byte
  datagram; 11 chunks for 4096-point/2049-bin frames). Protocol v8
  magnitude-only chunks remain accepted by the host for compatibility.
- **Control plane (UDP 5000 + serial USART3):** `START`, `STOP`, `STATUS`,
  `HELLO`/`INFO`, `RATE`, `FORMAT`, `FFT`, `WINDOW`, `AVG`, `FPS`, `SIG`.
  Analyzer configuration is refused while streaming (`ERR ... BUSY`).
  `HELLO` reports `proto=7` in raw mode and `proto=9` in spectrum mode with
  analysis fields and `raw=1 spectrum=1`.
- **PA4 test generator:** DAC1_OUT1, 1 Hz–31.25 kHz, sine/triangle/ramp/square/
  saw/DC, off by default.

## Host tools and desktop GUI

- **Core (`host/stm32spectrum`):** standard-library protocol parser/builder for
  v7 raw and v8/v9 spectrum, `SpectrumClient` with v8/v9 chunk reassembly and
  counters, `spectrum_math` dBFS/peak/THD helpers, and spectrum-only CLI
  (`stm32-spectrum info/status/rate/sig/config/spectrum`).
- **Windows 11 PySide6 GUI (`stm32-spectrum spectrum` or
  `python -m stm32spectrum.gui.spectrum_app`):**
  - connect/configure/start/stop with data-port PID lock
  - dual-channel overlay, CH0/CH1 visibility, dBFS/dBc scale
  - linear/log frequency axis, custom Frequency Start/Stop (kHz) + Full span
  - compact dockable Setup & Display panel with standard File/Setup/View/Help menus and toolbar (Connect/Start, Stop, Default, Auto)
  - Default and Auto buttons (restore defaults; auto-fit scale/full span)
  - peak frequency/level, THD and cursor/phase readouts with crosshair Cursor toggle
  - Spectrum / Waterfall / Marker table view visibility toggles
  - optional CH1-CH0 difference and CH1/CH0 ratio magnitude traces
  - up to 8 numbered markers (Peak Marker cycles next-highest distinct peaks, or click-to-add) with calibrated frequency/dBFS and M1-relative deltas; markers stay visible with only Spectrum view shown
  - per-channel Max Hold, Min Hold and rolling linear-power Average traces with Clear
  - scrolling CH0/CH1 waterfall (frequency X, history Y) and phase plot (-180°..+180°)
  - sample rate, FFT size, window, averaging and fps controls with apply/restart
  - Export CSV (current frame + markers/traces metadata) and Save PNG screenshot
- **Raw bench tools:** `tools/udp_receiver.py` and `tools/spectrum_check.py`
  validate v7 raw streams; if the board is left in `FORMAT SPECTRUM`, they
  automatically issue `STOP` + `FORMAT RAW` and re-query `HELLO`.

## Bench verification (NUCLEO-F746ZG, PA4 common tone to A0/A1)

| Test | Result |
|---|---|
| Build (firmware 1.3.0) | RAM 234,336 B (71.51%), FLASH 80,656 B (7.69%); flashed via SWD |
| 100 kSPS, 4096 Hann avg 1, 5 kHz | bin 205 / 4999.66 Hz, −1.07 dBFS vs −1.12 expected, CH0=CH1 |
| 100 kSPS, 4096 Hann avg 1, 31.25 kHz | 31250.00 Hz, −1.14 dBFS, CH0=CH1 |
| 1 MSPS, 4096 Hann avg 1, 31.25 kHz | 31250.00 Hz, −1.12 dBFS, 0 drops/invalid/lost |
| Protocol v9 phase, common PA4 tone | CH1-CH0 phase 0.0° at 100 kSPS and 1 MSPS, 2049 phase bins, 0 drops/invalid/lost |
| GUI export/phase | CSV/PNG export, CH1-CH0/ratio traces, 90° synthetic phase plot/cursor tests |
| 1 MSPS, 1024 flat-top avg 4 | 31250.00 Hz, −1.13 dBFS, 0 drops |
| 100 kSPS, 4096 Blackman-Harris avg 8 | 31250.00 Hz, −1.17 dBFS, 0 drops |
| Update rate | 12.11 fps (100 kSPS/4096), 14.31 fps (1 MSPS/4096), 12.23 fps (100 kSPS/2048) |
| Raw v7 regression | 391 pps, 100.07 kSPS/ch, 0 invalid, correlation 1.0000, skew +0.0003 µs, PASS |
| GUI offscreen live smoke | 5 s connect/config/stream/close, rc 0, no traceback, lock released, stream stopped, 0 drops |
| Serial CLI | format/fft/window/avg/fps report/set/invalid rejection and STATUS verified |
| Host tests | 56 passed |

## Build and flash

```bat
fetch-deps.cmd
build.cmd
flash.cmd
monitor.cmd -Port COM6 -Seconds 10
```

Default board IP is `192.168.1.60`; override with `build.cmd -BoardIp <ip>`.
Host setup:

```powershell
$env:PYTHONPATH = Join-Path $PWD 'host'
python -m pip install -e "host[gui,test]"
python -m pytest host\tests -q
python -m stm32spectrum.gui.spectrum_app --board 192.168.1.60 --data-port 5002
```

## Known limitations / next milestone

- The NUCLEO analog inputs are still unbuffered, unipolar 0–3.3 V without
  anti-alias filtering or protection. The M5 analog front end is the next
  hardware milestone.
- Raspberry Pi host development is deferred; the current host target is Windows
  11 with PySide6.

## Documentation

- [README.md](README.md) — overview, quick start and verification highlights
- [CHANGELOG.md](CHANGELOG.md) — version history
- [CONTRIBUTING.md](CONTRIBUTING.md) — contribution workflow and checks
- [SECURITY.md](SECURITY.md) — supported versions and private vulnerability reporting
- [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) — community expectations
- [docs/UDP_PROTOCOL.md](docs/UDP_PROTOCOL.md) — control plane, protocol v7 raw and v8/v9 spectrum
- [docs/ADC_CONFIG.md](docs/ADC_CONFIG.md) — ADC/clock/DMA path and analyzer results
- [docs/AFE_M5.md](docs/AFE_M5.md) — M5 analog front-end design and test plan
- [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) — build, test hooks and host tests
- [docs/SPECTRUM_PLAN.md](docs/SPECTRUM_PLAN.md) — architecture and milestones
- [docs/ROADMAP.md](docs/ROADMAP.md) — backlog and next steps
- [AGENTS.md](AGENTS.md) — firmware and host development rules
