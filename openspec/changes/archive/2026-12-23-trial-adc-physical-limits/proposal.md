# Proposal

## Why

The public M4 release is complete and M5 (analog front end) is suspended as a
hardware-development milestone. The next useful investigation is the physical
ceiling of the NUCLEO-F746ZG acquisition path itself: higher dual-channel
rates, using ADC3/triple-ADC modes and verifying the claimed ~2.7 MHz figure.
The current firmware proves 1 MSPS/channel at a 27 MHz ADC clock but its
datasheet/clock and transport limits have not been measured end to end.

Desk review shows 2.7 MSPS is not a 12-bit STM32F746 datasheet number: at the
36 MHz ADC clock and 15 cycles/conversion the per-ADC ceiling is 2.4 MSPS;
triple interleaved modes could theoretically reach 7.2 MSPS aggregate, while
100 Mbps Ethernet and the fixed protocol become the bottleneck above roughly
1.8–2.4 MSPS/channel.

## What Changes

- Create the `docs/adc_limit_trial/` bench folder with the questions, initial
  findings, phased test plan, single-channel high-rate/compression options and
  results template.
- Add an opt-in trial firmware mode/build flag (not production default) for:
  - extended dual-channel rate presets up to the 27 MHz ceiling (1.8 MSPS/ch);
  - a 36 MHz ADC-clock profile (candidate lower SYSCLK/APB2) to test
    2.4 MSPS/ch;
  - a priority **single-channel high-speed track** using ADC1+ADC2 dual
    interleaved (3.6/4.8 MSPS) and ADC1+ADC2+ADC3 triple interleaved
    (5.4/7.2 MSPS), plus ADC1+ADC2+ADC3 triple regular-simultaneous probes;
  - trial-only status/telemetry and clearly separated out-of-spec overclock
    experiments.
- Evaluate LAN-limit workarounds: on-board FFT/decimation, 12-bit packing,
  MTU-sized blocks, burst capture and rate/channel reduction.
- Measure sustained rates, drops/errors, CPU/ring/Ethernet pressure, spectrum/
    noise/linearity/alias behavior and interleave spurs; record findings in
  `docs/adc_limit_trial/RESULTS.md`.
- Suspend M5 in roadmap/plan docs and keep production release defaults
  unchanged; follow-up production work only after trial results.

## Capabilities

### New Capabilities

- `adc-limit-trial`: opt-in experimental high-rate and triple-ADC acquisition
  modes, transport ceilings and bench reporting for the physical-limit trial.

### Modified Capabilities

None. The production spectrum acquisition defaults and protocol v7/v9 remain
unchanged during this trial.

## Impact

- New docs: `docs/adc_limit_trial/README.md`, `PLAN.md`, `RESULTS.md`.
- Future implementation: `App/Src/spectrum.c`/HAL/DMA/clock trial configuration,
  host/tools support for trial-only capture/rates, build option and tests.
- M5 docs/change marked suspended; no M5 hardware work in scope.
- Board safety: bare NUCLEO inputs remain 0–3.3 V; overclock is an isolated
  experiment and never a release default.
