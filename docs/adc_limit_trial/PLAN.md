# ADC physical-limit trial plan

## 1. Safety, setup and baseline

- Use the **new trial board** (currently COM7) and keep the public release
  board/firmware at `192.168.1.60` untouched. Build trial firmware with
  `-BoardIp 192.168.1.61` (or another documented address) to avoid collisions.
- Do not record ST-LINK serials or MAC addresses in tracked results; record
  board labels (e.g. `TRIAL-01`), probe port, firmware version and settings.
- Confirm bare inputs are 0–3.3 V unipolar; use a signal generator with
  offset/bias/level limits or a protected source. Never exceed 3.3 V on
  PA3/PC0.
- Bring up the baseline release firmware on the new board at 100 kSPS/1 MSPS
  and record `HELLO`, `STATUS`, `udp_receiver.py` and `spectrum_check.py`
  evidence before changing anything.
- Prepare an external signal source for frequencies beyond the PA4 generator's
  31.25 kHz limit (at least 1.5 MHz; 4 MHz preferred for interleaving tests).

## 2. Firmware gating (when implementation starts)

- Add an opt-in compile flag, e.g. `SPECTRUM_TRIAL_LIMITS` (default OFF), that
  enables trial-only rate/clock/ADC-mode commands. Production defaults remain
  boot RAW v7 at 100 kSPS with the existing rate list unless explicitly built
  for trial.
- Trial `STATUS`/`HELLO` must expose actual ADC mode, SYSCLK/APB2/ADC clock,
  per-channel rate, total sample rate and DMA packing so host tools and the
  bench log cannot confuse nominal and actual rates.
- Keep the release protocol stable where possible. Use a clearly named
  trial-only diagnostic stream/capture (or on-board FFT) for triple modes or
  aggregate rates above raw v7/Ethernet capacity; do not silently repurpose
  production v7/v9 fields.

## 3. Phased bench matrix

### Phase A — Dual-channel, current 27 MHz ADC clock

Goal: find the real ceiling below the 1.8 MSPS theoretical limit and validate
the stream/CPU/ring margin.

| Rate/ch | ADC cycles/conv | Trigger | Payload (2 ch) | Expected pressure |
|---:|---:|---:|---:|---|
| 1.0 MSPS | 15 | 1.0 µs | 4.0 MB/s | Baseline (verified) |
| 1.2 MSPS | 15 | 0.833 µs | 4.8 MB/s | Incremental |
| 1.5 MSPS | 15 | 0.667 µs | 6.0 MB/s | Near limit |
| 1.8 MSPS | 15 | 0.556 µs | 7.2 MB/s | 27 MHz ceiling |

For each rate, run 10 s raw v7 captures and record:

- nominal vs. effective SPS/ch and packet rate (`udp_receiver.py` / `STATUS`);
- board `acq_drop`, `dma_err`, `udp_send_fail`, `pbuf_alloc_fail`, host
  `invalid`/`lost`/dropped frames;
- loop margin/ring pressure (test with `debug stall` sweep if available);
- whether on-board FFT (`FORMAT SPECTRUM`, 1024/2048/4096) still keeps 0 drops
  and reasonable fps;
- spectrum/THD sanity using PA4 5/31.25 kHz tones (sampling/FFT verification),
  then external low/high tones for response/alias.

### Phase B — 36 MHz ADC clock (datasheet ceiling) and 2.4 MSPS/ch

Goal: test 12-bit 2.4 MSPS/ch and separate ADC capability from clock-tree and
Ethernet bottlenecks.

- Evaluate a SYSCLK/APB2 profile that yields a legal 36 MHz ADC clock (candidate:
  SYSCLK 144 MHz, APB2 72 MHz, ADC `/2`). Check flash wait states, TIM2 trigger
  resolution, LwIP/RMII timing, CPU/FFT load and Ethernet throughput.
- Re-run the Phase A rate sweep up to 2.4 MSPS/ch, including 2-channel raw v7
  sustained 10 s and 60 s tests.
- Measure whether ~84 Mbit/s line rate survives LwIP/ring/CPU; record exact
  drop pattern if not.
- Validate SNR/THD/ENOB and input bandwidth at 27 MHz vs 36 MHz ADC clock
  using external tones; note bare-input source-impedance/aperture effects.

### Phase C — Single-channel high-speed track (priority)

Goal: raise the spectrum-analysis ceiling with a single channel by interleaving
ADC1+ADC2 (and then ADC1+ADC2+ADC3), while keeping the two-channel simultaneous
path at its own ceiling.

1. **Dual interleaved (ADC1+ADC2, 1 channel):**
   - 27 MHz ADC clock → 3.6 MSPS; 36 MHz → 4.8 MSPS.
   - Verify sample ordering/DMA, interleave spurs, offset/gain matching and
     ENOB; test raw v7-style streaming at 3.6 MSPS and with MTU-sized
     single-channel blocks at 4.8 MSPS (packet-size/header overhead matters).
2. **Triple interleaved (ADC1+ADC2+ADC3, 1 channel):**
   - 27 MHz → 5.4 MSPS; 36 MHz → 7.2 MSPS theoretical.
   - Verify ordering, skew, spurs/ENOB and maximum usable rate. Expect raw
     16-bit to be borderline at 5.4 MSPS and impossible at 7.2 MSPS; test
     MTU-sized packets, 12-bit packing and on-board FFT/decimation/burst paths.
3. **Bandwidth-reduction comparison:** compare on-board FFT/decimation,
   12-bit packing, larger packet/block sizes and burst capture for continuous
   vs. finite capture; measure CPU/ring impact and document trade-offs.
4. **2.7 MHz claim:** test 12-bit at 2.7 MSPS (requires >36 MHz ADC clock or
   different resolution). If only achievable at 10-bit, out-of-spec clock, or
   not at all, record the exact condition and correct the plan/docs.

### Phase C2 — Triple regular simultaneous (3 channels)

Goal: determine whether all three ADCs can run as three simultaneous channels.

1. **Bring-up probe:** enable ADC3 clock, choose ADC3 pin(s), confirm
   `ADC_TRIPLEMODE_REGSIMULT` / `ADC_TRIPLEMODE_INTERL` and DMA access mode
   1/2/3 packing in the F7 reference manual/HAL. Start with DC/known low-rate
   inputs and verify channel/sample ordering before raising rate.
2. **3-channel simultaneous sweep:**
   - low rate 100 kSPS → up to 1.8 MSPS/ch (27 MHz) and 2.4 MSPS/ch (36 MHz);
   - measure per-channel correctness, crosstalk/matching, drops/errors;
   - since 3 ch × 2.4 MSPS raw needs >115 Mbit/s, test shorter burst captures
     or on-board FFT/decimated path; document the transport limit explicitly.

### Phase D — Optional out-of-spec clock stretch (not for release)

Only after Phases A–C, and with explicit approval: try the existing 216 MHz
APB2/2 = 54 MHz ADC clock (50% over datasheet) at 3-cycle sampling. Record
whether conversions/DMA remain coherent, linearity/noise behavior and any
faults. Label all data "unsupported overclock"; never enable by default.

## 4. Acceptance / decision gates

- **Gate 1:** dual-channel 1.8 MSPS at 27 MHz with 0 drops/invalid for 60 s
  (or documented max).
- **Gate 2:** dual-channel 2.4 MSPS at 36 MHz ADC clock; determine if raw v7
  is sustainable or if decimation/on-board FFT is required.
- **Gate 3:** single-channel dual/triple-interleaved validated with verified
  data ordering and documented maximum aggregate rate plus transport option
  (raw 16-bit, 12-bit packed, MTU packets, on-board FFT/burst) and spurs/ENOB.
- **Gate 4:** triple regular simultaneous 3-channel validation at a usable
  rate/compatible transport path.
- **Gate 5:** results recorded in [RESULTS.md](RESULTS.md), including the
  verdict on "2.7 MHz", single-channel vs dual-channel ceiling, and whether
  any production feature change is justified.

## 5. Expected deliverables

- Trial firmware/build option and bench scripts (only in the implementation
  phase; production defaults unchanged).
- Filled `RESULTS.md` with counters, clock settings, test matrix and verdicts.
- Updated `docs/ADC_CONFIG.md`, `docs/SPECTRUM_PLAN.md`, `docs/ROADMAP.md` and
  the OpenSpec capability after review.
