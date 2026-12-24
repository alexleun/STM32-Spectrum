# STM32-Spectrum roadmap / backlog

Open-source spectrum-analyzer project on NUCLEO-F746ZG (STM32F746ZGT6). See
[SPECTRUM_PLAN.md](SPECTRUM_PLAN.md) for hardware limits and architecture.

## Status

- **M0 — Fork + plan:** done.
- **M1 — Baseline bring-up:** done (inherited reference verified; later removed).
- **M2 — Dual-channel simultaneous capture:** done and bench-verified (100 kSPS/ch,
  protocol v7, TIM2 TRGO, 64-block ring, board IP `192.168.1.60`).
- **Spectrum-only restructure:** done (firmware target `STM32_Spectrum`).
- **M3 — Higher-rate streaming:** done. Presets 100/200/500 kSPS and **1 MSPS**
  per channel, 216 MHz SYSCLK, 27 MHz ADC clock, per-rate sample time, 64-block
  ring, RAM CRC table; bench-verified 0 drops/invalid and skew ~0 µs with PA4
  31.25 kHz tone.
- **M4 — On-board spectrum engine + Windows 11 GUI:** done and bench-verified.
  On-board 1024/2048/4096-point windowed FFT (Hann/Blackman-Harris/flat-top),
  DC removal, exponential averaging 1-64, 1-50 fps, calibrated dBFS encoding,
  chunked protocol v9 with CH1-CH0 phase (v8 magnitude-only frames still
  accepted by the host), `FORMAT/FFT/WINDOW/AVG/FPS` UDP + serial commands,
  standard-library host client/CLI and PySide6 desktop GUI (`stm32-spectrum
  spectrum`: dual-channel plot, dBFS/dBc, linear/log frequency, custom
  Start/Stop range, dockable setup panel, menus/toolbar, crosshair cursor,
  markers, hold/average traces, waterfall/phase plots, CSV/PNG export). Raw v7
  remains the boot default.

## Active trial

### ADC physical-limit trial — archived; HF single-channel follow-up implemented

Investigate the NUCLEO-F746ZG acquisition/ADC ceiling: test the current 27 MHz
ADC clock up to 1.8 MSPS/ch, a legal 36 MHz ADC clock profile up to 2.4 MSPS/ch,
and ADC1+ADC2+ADC3 triple regular-simultaneous/interleaved modes (theoretical
7.2 MSPS aggregate). Plan and results:
[docs/adc_limit_trial/README.md](adc_limit_trial/README.md),
[PLAN.md](adc_limit_trial/PLAN.md), [RESULTS.md](adc_limit_trial/RESULTS.md);
tracked in the OpenSpec change `trial-adc-physical-limits`.

First results (trial board `TRIAL-01`, `.61`, trial build; OpenSpec change
archived as `2026-12-23-trial-adc-physical-limits`):
- 12-bit per-ADC verdict: 2.4 MSPS at 36 MHz (144 MHz SYSCLK/72 MHz APB2/div2);
  2.7 MSPS is rejected at 12-bit and only reachable at 10-bit (~2.6667 MSPS).
- Raw v7 saturates at ~4–5 kpps (~1.0 MSPS/ch clean; ≥1.2 MSPS/ch drops);
  on-board FFT/decimation is the usable high-rate path.
- Single-channel interleaved + FFT 1024 runs cleanly at 3.6 MSPS (dual, 27 MHz)
  and 5.4 MSPS (triple, 27 MHz); 4.8 MSPS (dual, 36 MHz) and 2.4 MSPS dual show
  only tens of drops / 2 s with drain 64; 7.2 MSPS/144 MHz is CPU/loop-limited.
- Remaining: signal-generator/wiring checks for ordering/spurs/ENOB/response,
  optional overclock experiment, and production decision. Production firmware
  defaults stay unchanged.

### Single-channel high-frequency mode + HF GUI — implemented and archived

Promote single-channel maximum-SPS operation into a dedicated HF firmware
variant (`build.cmd -Hf`, `SPECTRUM_HF_SINGLE`) and a cloned single-channel
High-Frequency GUI (`stm32-spectrum hf`, `STM32-Spectrum-HF.exe`) with CH0-only
spectrum/waterfall/markers and frequency range up to 2700 kHz at 5.4 MSPS
(3600 kHz at experimental 7.2 MSPS). Auto Hz/kHz/MHz readouts, selectable
marker deletion and the HF `CH0 live` toggle were added afterward. Tracked in
archived changes `2026-12-23-add-single-channel-hf-gui` and
`2026-12-23-refine-spectrum-gui-usability`; production firmware/GUI defaults
remain unchanged.

### GUI project/reference/waterfall workflows — implemented and archived

Added project save/load (all GUI/analyzer/display/trace/marker/waterfall
settings), reference capture save/load overlays, setup > rename channels,
marker-channel selector including live-vs-reference deltas, quick-access toolbar
buttons and timestamped colourful waterfall history/logging (1–86400 s with
adaptive decimation, colour maps/Grayscale and dBFS colour legend). Archived as
`2026-12-24-add-gui-project-reference`; production firmware defaults unchanged.

### Max hold frequency-response compensation — implemented and archived

Added raw Max hold calibration save (`*.spectrum-response.json`) and adjustable
frequency-response compensation (reference mode/reference dB/frequency,
strength, offset, smoothing, boost/cut clamps) for live spectrum/readouts/
markers/traces/CSV with raw data preservation and project persistence. Archived
as `2026-12-24-add-frequency-response-compensation`; includes
`docs/QUICK_COMMANDS.md`.

## Suspended

### M5 — Analog front end — suspended (hardware development)

Status: **suspended 2026-12-23** because it depends on hardware prototype
assembly and characterization. Requirements, breadboard topology/BOM and test
plan remain in [docs/AFE_M5.md](AFE_M5.md); the active OpenSpec change
`add-analog-front-end-m5` is parked at 3/11 tasks (documentation done, hardware
tasks deferred) until reopened.

### Optional future
External trigger/clock input, sweep/peak-hold, harmonic/distortion analysis,
multi-board phase coherence, database/Parquet export, dedicated packaging.

## Notes

- Each milestone becomes an OpenSpec change in `openspec/changes/<name>/`,
  implemented, tested and archived with specs synced.
- Firmware changes must be verified on the board; host-only work can be
  developed and tested against the simulator first.
- Keep probe serial numbers, MAC addresses, LAN captures and personal paths out
  of public-facing files, issues, logs and releases.
