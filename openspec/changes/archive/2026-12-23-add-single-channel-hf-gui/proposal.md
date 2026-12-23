# Proposal

## Why

The ADC physical-limit trial (archived as `2026-12-23-trial-adc-physical-limits`)
proved that NUCLEO-F746ZG single-channel operation can reach much higher sample
rates than the production dual-channel path:

- ADC1+ADC2+ADC3 triple interleaved at 27 MHz ADC clock = **5.4 MSPS**
  (2.7 MHz Nyquist), the highest currently sustainable rate with on-board
  FFT 1024 (~15 fps, negligible drops in trial measurements).
- 36 MHz ADC clock / 144 MHz SYSCLK = 7.2 MSPS aggregate, but the current
  cooperative loop is CPU-limited and drops (~7k blocks / 2 s), so it should be
  marked experimental.
- Dual interleaved (ADC1+ADC2) gives 3.6 MSPS @27 MHz (trace/range fallback).

The existing production GUI only supports dual-channel simultaneous mode and
100/200/500/1000 kSPS presets, and does not send trial/HF control commands.
Operators who want single-channel high-frequency viewing (up to 2.7 MHz span
at maximum SPS) therefore need a focused, single-channel HF GUI while keeping
the current dual-channel GUI/release firmware unchanged.

## What Changes

- Add a dedicated **single-channel high-frequency firmware build variant**
  (opt-in build, e.g. `STM32_Spectrum_HF` / `build.cmd -Hf`) that reuses the
  validated single-channel triple-interleaved path:
  - boot/default profile: triple interleaved ADC1+2+3, 5.4 MSPS @216 MHz /
    27 MHz ADC, on-board spectrum v9 (CH0 mirrored to CH1), FFT 1024;
  - selectable dual-interleaved fallback (3.6/4.8 MSPS) and experimental
    36 MHz/7.2 MSPS profile with clear warning;
  - idle-only mode/clock/resolution/rate/config commands and truthful
    `HELLO`/`STATUS` telemetry;
  - production dual-channel `STM32_Spectrum` build remains unchanged.
- Add a **cloned High-Frequency GUI** (single-channel focused) separate from
  the existing production GUI:
  - new `stm32-spectrum` command `hf` and module entry
    `python -m stm32spectrum.gui.spectrum_hf_app`;
  - separate packaged executable `STM32-Spectrum-HF.exe` (in addition to
    existing `STM32-Spectrum.exe`);
  - single CH0 only: no CH1/diff/ratio/phase plot/CH1 waterfall; CH0
    spectrum, CH0 waterfall, CH0 markers/traces;
  - extended frequency controls: Start/Stop in kHz up to current Nyquist
    (2700 kHz at 5.4 MSPS, 3600 kHz at 7.2 MSPS), Full span, dynamic limits;
  - HF profile controls: mode/interleave, clock profile, ADC resolution,
    sample rate, FFT/window/avg/fps with Connect/Start, Stop, Default, Auto;
  - keep marker table kHz, marker labels inside plot, frequency-range-limited
    Peak Marker, cursor readouts, CSV/PNG export, view toggles and shared
    data-port PID lock.

## Capabilities

### New Capabilities

- `spectrum-high-frequency`: single-channel maximum-SPS firmware variant and
  cloned single-channel HF desktop GUI.

### Modified Capabilities

None. Existing dual-channel release firmware/GUI behavior remains unchanged.

## Impact

- Firmware: add HF build option/target reusing `spectrum.c` single-channel
  interleaved path and mono FFT support; board IP remains configurable
  (`-BoardIp`, trial board uses `.61`).
- Host: new GUI module/window cloned from `spectrum_window.py`/`spectrum_app.py`
  with single-channel HF controls; CLI `stm32-spectrum hf`; packaging spec and
  release builder for `STM32-Spectrum-HF.exe`; tests.
- Docs: README, host README, CHANGELOG/RELEASE_NOTES, `docs/adc_limit_trial/`
  and OpenSpec specs.
- No protocol version change: HF spectrum uses existing v9 chunks with CH0
  authoritative and CH1 mirrored/ignored by the HF GUI.
