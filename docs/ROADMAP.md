# STM32-Spectrum roadmap / backlog

Private spectrum-analyzer project on NUCLEO-F746ZG (STM32F746ZGT6). See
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
- **M4 — On-board spectrum engine + Windows 11 GUI:** implemented; on-board
  1024/2048/4096-point windowed FFT (Hann/Blackman-Harris/flat-top), DC removal,
  exponential averaging 1-64, 1-50 fps, dBFS encoding, chunked protocol v8,
  `FORMAT/FFT/WINDOW/AVG/FPS` UDP + serial commands, standard-library v8 client,
  and PySide6 desktop GUI (`daq spectrum`: dual-channel plot, dBFS/dBc,
  linear/log frequency, span, peak/THD/cursor readouts, waterfall, analyzer
  controls). Raw v7 remains the boot default. Bench verification tracked in the
  OpenSpec change `add-onboard-spectrum-and-gui`.

## Next backlog

### M5 — Analog front end — planned
Design/breadboard AC-coupled or bipolar input conditioning: mid-rail bias,
low-impedance op-amp buffer, anti-alias low-pass filter below Nyquist, input
attenuation/protection, clean grounding. Characterize noise, bandwidth,
SFDR/ENOB, aliasing and amplitude calibration (VREFINT).

### Optional future
External trigger/clock input, sweep/peak-hold, harmonic/distortion analysis,
multi-board phase coherence, database/Parquet export, dedicated packaging.

## Notes

- Each milestone becomes an OpenSpec change in `openspec/changes/<name>/`,
  implemented, tested and archived with specs synced.
- Firmware changes must be verified on the board; host-only work can be
  developed and tested against the simulator first.
- Keep probe serial numbers, MAC addresses, LAN captures and personal paths out
  of any future public release of this repository.
