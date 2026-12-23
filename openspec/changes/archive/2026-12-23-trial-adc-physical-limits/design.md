# Design

## Hardware and clock paths

- **Production baseline (unchanged):** 216 MHz SYSCLK, APB2 108 MHz, ADC
  prescaler `/4` = 27 MHz ADC clock, 12-bit + 3-cycle sample = 15 cycles,
  theoretical 1.8 MSPS/channel; current presets stop at 1 MSPS.
- **Datasheet ceiling:** 36 MHz ADC clock → 2.4 MSPS/channel at 12-bit/3-cycle.
  At 216 MHz/APB2 108 MHz the `/2` option is 54 MHz (over the 36 MHz limit), so
  a legal 36 MHz clock requires a different clock profile (candidate
  SYSCLK 144 MHz, APB2 72 MHz, ADC `/2`). Evaluate flash latency, TIM2 trigger
  resolution, RMII/LwIP and FFT CPU load before using it.
- **Out-of-spec stretch:** 216 MHz/APB2 108 `/2` = 54 MHz is a separate
  experiment only after legal modes are characterized; never default-on.
- **Triple ADCs:** HAL provides `ADC_TRIPLEMODE_REGSIMULT` (3 channels at
  per-ADC rate) and `ADC_TRIPLEMODE_INTERL` (one channel interleaved across
  ADC1/2/3, theoretical 5.4 MSPS at 27 MHz and 7.2 MSPS at 36 MHz) with DMA
  access modes 1/2/3. ADC3 clock, pins, DMA packing/order and SRAM bandwidth
  must be verified with a low-rate probe first.
- **2.7 MHz claim:** 12-bit 36 MHz / 15 cycles = 2.4 MSPS; ~2.77 MSPS only
  approaches at 10-bit (~13 cycles) or overclock. The trial measures and
  records the exact condition rather than adopting the claim.

## Trial firmware gating

- Add compile-time option `SPECTRUM_TRIAL_LIMITS` (CMake option, default OFF)
  so release builds keep existing rates, protocol and behavior.
- Trial builds add explicit idle-only selection for clock profile, rate and ADC
  mode, plus `STATUS`/`HELLO` fields reporting actual mode, ADC clock, per-
  channel and aggregate rates. Configuration changes restart acquisition.
- Existing dual-channel raw v7 path stays for rates/output that fit 100 Mbps.
  Triple modes or aggregate rates above raw capacity use a trial-only burst/
  capture or on-board FFT/decimation path rather than changing production
  v7/v9 semantics silently.
- Add a dedicated bench capture/parsing script as needed; host release package
  behavior remains unchanged.

## Single-channel high-rate track

- Prefer a single-channel path for the highest rate: 2 B/sample 16-bit data
  halves the bandwidth of two channels, removes pair packing, and allows
  ADC1+ADC2 dual interleaved (theoretical 3.6 MSPS at 27 MHz / 4.8 MSPS at
  36 MHz) or ADC1+ADC2+ADC3 triple interleaved (5.4 / 7.2 MSPS aggregate).
- Keep dual-channel simultaneous mode for CH0/CH1 phase/ratio/skew work; the
  single-channel interleaved mode is a separate high-speed spectrum track and
  requires interleave spur/offset/gain/skew characterization.
- Bandwidth-reduction options when the LAN is the limit: on-board FFT/
  decimation (preferred continuous spectrum, <1 Mbit/s), 12-bit packing (25%
  saving; 7.2 MSPS -> 86.4 Mbit/s payload, CPU bit-packing + MTU packets),
  larger MTU-sized blocks (~720 single-channel 16-bit frames = 1440 B payload;
  removes header/preamble overhead, 5.4 MSPS raw still ~92 Mbit/s borderline),
  burst capture/decimation (finite capture), and lower rate/single channel.
  Generic lossless compression is unattractive for noisy high-rate ADC data.

## Transport/memory budgets

- Raw v7: 256 frames × 2 ch × 2 B = 1024 B payload + 32 B header = 1056 B
  datagram; packet rate = rate/256. At 2.4 MSPS/ch: 9375 pps and ~84 Mbit/s
  line rate including UDP/IP/Ethernet/preamble — near 100BASE-TX practical
  limit.
- 3-channel 2.4 MSPS or single-channel 7.2 MSPS interleaved = 14.4 MB/s raw
  (>115 Mbit/s) before headers; cannot stream raw continuously on 100 Mbps.
- 64-block ring = 16,384 frames (16.4 ms @1 MSPS, 9.1 ms @1.8 MSPS, 6.8 ms @2.4
  MSPS, 2.3 ms @7.2 MSPS aggregate) — trial must measure loop/DMA/FFT margin
  and drops, not just nominal ADC clock.

## Bench setup and measurement

- New board currently COM7 (ST-LINK/NUCLEO-F746ZG, MBED `E:`); don't record
  serial/MAC. Assign trial IP (`.61`) to avoid clashing with release `.60`.
- Use PA4 5/31.25 kHz tones for sample-rate/FFT sanity; use an external
  generator for Nyquist/alias/interleave/ENOB measurements (PA4 stops at
  31.25 kHz). Keep inputs within 0–3.3 V.
- Record each run (clock, mode, rate, packet/effective rate, drops/errors,
  host invalid/lost, spectral metrics, notes) in `docs/adc_limit_trial/RESULTS.md`.

## Risks

- Overclock could produce invalid data or instability; isolate and label it.
- Bare inputs have no protection/anti-alias/buffer; high-frequency response
  includes source/aperture effects and aliases; do not confuse with AFE results.
- Lower SYSCLK affects Ethernet/FFT/CPU; measure end-to-end rather than ADC
  clock alone.
- Trial-only code must not leak into release defaults or silent protocol
  changes; gate with CMake option and verify release build unchanged.
