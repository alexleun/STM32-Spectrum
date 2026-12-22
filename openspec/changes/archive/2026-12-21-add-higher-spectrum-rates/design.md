# Design

## Context

Current spectrum path uses `Spectrum_SetRate()` with a single 100000 constant,
TIM2 ARR 719, 15-cycle sampling (27 cycles conversion at 36 MHz ADC clock),
protocol v7 fixed-rate validation (host/tools require 100000), and PA4 SIG
frequency capped at 10 kHz. Next milestone needs higher rates and on-board test
tone reach.

## Decisions

- Presets: `100000, 200000, 500000, 1000000` SPS/channel. Keep 15-cycle sampling
  (27 cycles = 0.75 us). TIM2 clock 72 MHz → ARR = `72e6/rate - 1`:
  719, 359, 143, 71. Validate conversion cycles < trigger period ticks before
  accepting; refuse others.
- `Spectrum_SetRate()` updates `s_rate_hz` and while running writes
  `__HAL_TIM_SET_AUTORELOAD()` + resets TIM2 counter (same stall-avoidance rule
  as inherited `Acq_SetRate`). `Spectrum_Start()` validates initial rate/ARR.
  `RATE` remains refused while streaming; host/tools update from packet rates.
- Protocol v7 header stays same size; `sample_rate_hz` accepts the four presets.
  Host protocol validation and tools accept any preset; `spectrum_check.py`
  derives sample period from header/HELLO rate and validates allowed rate set.
- Throughput risk at 1 MSPS: 1024 B payload every 256 us (~4.1 MB/s, ~33 Mbit/s
  wire, 3906 pps). Keep 32-block ring (~8.2 ms at 1 MSPS), tune App_Loop drain
  batch if needed; optimize Python CRC to table-driven and reduce tool overhead
  so host-side capture can keep up. Check board `STATUS acq_drop/acq_err` and
  serial monitor to separate board drops from host tool loss.
- Extend `SIG_FREQ_MAX_MHZ` to 31,250,000 (31.25 kHz); `sig_table_length()`
  already clamps to ≥32 points at 1 MSPS DAC update, giving 32 points at max.

## Risks / Trade-offs

- 1 MSPS at 72 MHz SYSCLK/LwIP may be packet-rate limited; measure board drops
  and host loss. If needed, raise App_Loop batch/ring or document 500 kSPS as
  the reliable rate and 1 MSPS as best effort pending 216 MHz clock/DSP.
- On-board tone tops out at 31.25 kHz; near-Nyquist testing at 500 kSPS/1 MSPS
  requires the external bench generator and input biasing/attenuation.
- Changing TIM2 ARR while running resets counter; at most one elongated interval
  before packet rate changes (stream must be idle for RATE command).
