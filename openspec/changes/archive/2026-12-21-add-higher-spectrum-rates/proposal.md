# Proposal

## Why

The spectrum path is currently fixed at 100 kSPS/channel (50 kHz Nyquist).
The STM32F746 ADC/TIM2/DMA path supports higher rates with the same 15-cycle
sampling time, and the next milestone is to push throughput to 200/500 kSPS and
1 MSPS per channel while keeping zero simultaneous-sampling skew and zero
dropped blocks. The built-in PA4 generator currently stops at 10 kHz; extending
it to ~31.25 kHz lets us test higher rates on-board before using an external
signal generator.

## What Changes

- Make the spectrum rate selectable at run time: **100000, 200000, 500000 and
  1000000 SPS/channel** via `RATE <hz>` (refused while streaming), with TIM2
  ARR updated from the 72 MHz timer clock and conversion-budget validation.
- Keep 15-cycle sampling time (27 cycles = 0.75 us conversion at 36 MHz); at
  1 MSPS the trigger period is 72 cycles (1 us), leaving 45 cycles margin.
- Extend the PA4 signal generator maximum frequency from 10 kHz to **31.25 kHz**
  using a 32-point table at the 1 MSPS DAC update limit.
- Update protocol v7 validation/host/tools to accept all supported rates and
  compute rates/skew from the packet/HELLO rate instead of hard-coding 100 kSPS.
- Bench-test each preset with the on-board PA4 tone (and note external generator
  needed above 31.25 kHz), checking zero invalid/drops, measured rate and
  zero-skew correlation.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `spectrum-acquisition`: rate presets and TIM2 period/budget handling for
  100 kSPS through 1 MSPS.
- `spectrum-streaming`: `RATE`/`HELLO`/`STATUS` and v7 packet validation accept
  the supported rate set; tools derive rate from metadata.
- `spectrum-signal-generator`: frequency range extends to 31.25 kHz.

## Impact

- Firmware: `App/Src/spectrum.c`/`spectrum.h` rate table/ARR change, `sig_gen.c`
  frequency limit, `net_udp.c`/`ui.c` rate messages.
- Host/tools/tests: `host/stm32daq/protocol.py`, `tools/udp_receiver.py`,
  `tools/spectrum_check.py`, protocol/tool tests.
- Docs/specs: UDP protocol, ADC config, README/AGENTS, roadmap; archived change.
- Bench: on-board PA4 tone at 5 kHz and ~31 kHz across presets.
