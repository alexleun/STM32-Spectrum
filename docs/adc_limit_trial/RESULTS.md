# ADC physical-limit trial results

Board label: `TRIAL-01` (NUCLEO-F746ZG, STM32F746ZGT6)
Probe/VCP: COM7 (serial/MAC intentionally not recorded)
Firmware: trial build `SPECTRUM_TRIAL_LIMITS=1`, fw 1.3.0, board IP `192.168.1.61`
Date: 2026-12-23

Capture settings unless noted: raw v7 or on-board spectrum v9; measured rates
from 2–3 s captures; board counters reset before each test (`RESET`). PA4 was
not wired to A0/A1 on the trial board, and no external signal generator was
attached; therefore ordering/spur/ENOB/frequency-response tests requiring a
known high-frequency tone are still pending (see "Pending bench checks").

## Baseline bring-up

| Test | Result / evidence |
|---|---|
| Release firmware on `.61` | `HELLO`/`STATUS` OK, raw v7, 100 kSPS, PTX/PING OK |
| Trial firmware boot | `trial=1 mode=dual clk=216 adc_clk=27000000 res=12 agg_rate=200000` |
| Clock profile switch | `CLOCK 144` → `clk=144 adc_clk=36000000`; Ethernet/PING/UDP still OK; `CLOCK 216` restores |

## Phase A — dual channel, 27 MHz ADC clock (raw v7)

All runs used 2-channel/256-frame raw packets and 12-bit ADC. Board counters
were reset at the start of each run. Host socket buffers can drop packets
independently of the board at sustained >~4 kpps; board `acq_drop` is the
authoritative acquisition metric.

| Rate/ch | Packet rate | Effective SPS/ch | Board acq_drop | Host invalid/lost | Verdict |
|---:|---:|---:|---:|---|---|
| 1.0 MSPS | 3906.5 pps | 1,000,056 | 0 | 0 / 0 | Sustained baseline OK |
| 1.2 MSPS | 4265.6 pps | 1,091,989 | 28 | 0 / 1219* | Marginal; raw stream saturating |
| 1.5 MSPS | 4573.0 pps | 1,170,678 | 2049 | 0 / 1805* | Board drops; raw path fails |
| 1.8 MSPS | 4401.8 pps | 1,126,849 | 5952 | 0 / 1910* | Board drops; raw path fails |

`*` host-side drops from default Python UDP receive buffer in that early run;
the tool now requests a 4 MB receive buffer. Board `acq_drop` already shows
the LwIP/loop per-packet ceiling at ~4.0–4.6 kpps for 1024-byte raw payloads.

## Phase B — 36 MHz ADC clock profile and 2.4 MSPS/ch

`CLOCK 144` gives SYSCLK 144 MHz, APB2 72 MHz, ADC `/2` = 36 MHz (legal
datasheet clock). Measured with on-board spectrum (FFT 1024, avg 4, fps 15)
because raw v7 cannot sustain 2.4 MSPS/ch:

| Mode / rate | Raw result | Spectrum result (FFT 1024) |
|---|---|---|
| Dual 2.4 MSPS/ch, clock 144 | 17841 drops / 3 s (~3.4 kpps delivered) | 79 drops / 2 s, 11.7 fps, 0 invalid/lost |
| Dual 2.4 MSPS/ch, clock 144, drain 16 (earlier) | — | 1177 drops / 2 s, 14.0 fps |
| Dual 2.7 MSPS/ch, 12-bit, clock 144 | `RATE 2700000` rejected (`ERR RATE`) | Not legal: 15 cycles × 2.7 MHz = 40.5 MHz > 36 MHz |
| Dual 2.7 MSPS/ch, 10-bit, clock 144 | — | Accepted as actual `2666666 SPS/ch` (27 TIM2 ticks); 295 drops / 2 s, 7.3 fps |
| Triple/interleaved 7.2 MSPS, clock 144 | Not raw-capable | 7133 drops / 2 s, 10.2 fps |

`APP_DRAIN_MAX` trial value was raised from 16 to 64 blocks/pass; that
materially reduced drops at 2.4 MSPS dual (1177 → 79 / 2 s) and 4.8 MSPS
dual-interleaved (232 → 63 / 2 s).

## Phase C — single-channel interleaved track

Single channel binary/v9 spectrum with FFT 1024 (aggregate rates; CH0
mirrored to CH1/phase 0 for host v9 display):

| Mode | ADC clock | Aggregate rate | Result (2 s, FFT 1024) |
|---|---:|---:|---|
| Dual interleaved ADC1+2 | 27 MHz | 3.6 MSPS | 15.1 fps, 22 drops / 2 s, 0 invalid/lost |
| Dual interleaved ADC1+2 | 36 MHz | 4.8 MSPS | 14.8 fps, 63 drops / 2 s (drain 64), 0 invalid/lost |
| Triple interleaved ADC1+2+3 | 27 MHz | 5.4 MSPS | 14.8 fps, 69 drops / 2 s, 0 invalid/lost |
| Triple interleaved ADC1+2+3 | 36 MHz | 7.2 MSPS | 10.2 fps, 7133 drops / 2 s; CPU/loop limited |

Raw fixed-1024-byte trial streaming at 100 kSPS verified layout
`channels=1 frames=512 payload=1024 B` and 0 invalid/lost. High-rate raw
streams exceed the observed ~4–5 kpps LwIP ceiling; on-board FFT/decimation is
the usable continuous path. MTU-sized raw packets and 12-bit packing were
evaluated on paper but not implemented; at 7.2 MSPS even 12-bit packed MTU
packets would sit near the 100 Mbps limit, and the M7 loop/LwIP rather than
LAN line rate is currently the tighter raw bottleneck.

## Phase C2 — triple regular simultaneous (3 channels)

Trial layout: `channels=3 frames=168 payload=1008 B` (ADC1 CH0=PA3/IN3,
ADC2 CH1=PC0/IN10, ADC3 CH2=PC2/IN12), DMA access mode 1 halfword packing:

| ADC clock | Rate/ch | Result |
|---|---:|---|
| 27 MHz | 100 kSPS | Valid packets, 0 invalid/lost, all 3 channels present (noise level; no known signal wired) |
| 27 MHz | 1.8 MSPS | Valid 1008-byte 3-channel packets; 4781 pps delivered, board acq_drop=17781 / 3 s (raw 3 ch exceeds loop/LAN budget) |

## Verdict on the "2.7 MHz" claim

- **12-bit at 36 MHz ADC clock:** maximum is 36 MHz / 15 cycles = **2.4 MSPS
  per ADC**. Requesting 2.7 MSPS/ch at 12-bit/144 MHz is rejected; this is a
  hard limit of the 12-bit conversion time at the legal ADC clock.
- **10-bit at 36 MHz:** accepted as actual **2.6667 MSPS** (27 timer ticks),
  i.e. ~2.7 MHz only by dropping from 12-bit to 10-bit and landing on the
  nearest achievable TIM2 period. It is not a 2.7 MSPS 12-bit mode.
- **All three ADCs interleaved:** theoretical aggregate is 3 × 2.4 = **7.2
  MSPS** at 36 MHz (5.4 MSPS at 27 MHz). The ADC produces frames at those rates
  (trial modes run and produce valid packets), but the present 64-block ring /
  coop loop / LwIP path sustains about **5.4 MSPS** cleanly at 216 MHz and
  starts dropping at 7.2 MSPS / 144 MHz.

## Bandwidth-reduction option comparison

| Option | Result / assessment |
|---|---|
| On-board FFT + decimation | **Implemented/evaluated:** continuous spectrum at 11–15 fps with 0 invalid/lost at 2.4–5.4 MSPS; <1 Mbit/s. Preferred for high-rate spectrum. |
| 12-bit packing | Not implemented; 25% saving (7.2 MSPS = 86.4 Mbit/s payload) still borderline 100 Mbps and needs M7 bit-packing. |
| MTU-sized raw block (~720 frames 1 ch 16-bit) | Not implemented; reduces header/preamble overhead and could help 3.6–4.8 MSPS raw, but does not fix 7.2 MSPS 16-bit and needs trial protocol layout changes. |
| Burst capture / decimation | Not implemented; useful next step for capturing a contiguous high-rate waveform without continuous 100 Mbps streaming. |
| Rate/channel reduction | Verified: single-channel interleaved and FFT compression allow 3.6–5.4 MSPS spectrum; dual-channel simultaneous stays best at ≤1 MSPS raw. |

## Pending bench checks (blocked on hardware/wiring)

- Wire PA4 (or external signal generator) to A0/PA3 (and A1/PC0 for dual)
  to verify sample ordering, interleave skew/spurs/ENOB, frequency response,
  aliasing and calibrated dBFS at high rates.
- Wire a known signal to A9/PC2 to verify triple-simultaneous CH2 ordering.
- Optional: explicit-support approval for the out-of-spec 54 MHz ADC clock
  overclock experiment (not enabled/implemented in this pass).

## Decision

- [x] Production 12-bit per-ADC ceiling confirmed: 2.4 MSPS at 36 MHz ADC clock;
      2.7 MSPS is not a 12-bit mode.
- [x] Single-channel interleaved + on-board FFT is the viable high-speed path;
      keep it trial-only until signal-based validation/decision.
- [ ] Production rate/format expansion (separate follow-up change) — pending
      signal-based verification and whether a single-channel high-speed mode is
      desired.
- [ ] Optional overclock experiment — not performed.
