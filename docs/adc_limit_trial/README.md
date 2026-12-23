# STM32F746 ADC physical-limit trial

Status: **trial archived; HF single-channel firmware + cloned HF GUI
implemented** (2026-12-23). Trial mode remains opt-in behind
`SPECTRUM_TRIAL_LIMITS=1` (`build.cmd -Trial`); the dedicated HF variant uses
`build.cmd -Hf` (`SPECTRUM_HF_SINGLE`, boot default 5.4 MSPS/FFT1024 spectrum)
and production defaults stay unchanged.

Related OpenSpec change: `trial-adc-physical-limits`  
Results so far: [RESULTS.md](RESULTS.md)

M5 analog front-end development is **suspended**; this trial uses the bare
NUCLEO-F746ZG analog inputs deliberately to characterize the MCU/board limits
first.

## Question

Can the NUCLEO-F746ZG exceed the current 1 MSPS/channel (500 kHz Nyquist)
operating point, can all three ADCs (ADC1 + ADC2 + ADC3) be used, and is the
"2.7 MHz" figure reported by Copilot real?

## Initial desk findings

### Current production path

- ADC1 + ADC2 regular simultaneous mode, 12-bit, two channels: CH0 = A0/PA3
  (IN3), CH1 = A1/PC0 (IN10).
- TIM2 TRGO triggers every conversion; DMA2 Stream 0 moves 32-bit `ADC->CDR`
  words (paired CH0/CH1 halfwords) into a 64-block drop-newest ring.
- Current SYSCLK is 216 MHz, APB2 is 108 MHz, and the fastest legal ADC
  prescaler is `/4` = **27 MHz ADC clock** (`/2` = 54 MHz exceeds the 36 MHz
  datasheet limit). With 12-bit conversion (12 cycles) plus 3-cycle sampling
  (15 cycles total), the current clock ceiling is **1.80 MSPS/channel**.
- Current `RATE` presets stop at 1 MSPS, so 1.8 MSPS has not been exercised.

### Datasheet vs. the "2.7 MHz" claim

- STM32F746 has **3× 12-bit ADCs**; per-ADC 12-bit conversion at 3-cycle sample
  time is 15 ADC cycles. At the 36 MHz maximum ADC clock this is **2.4 MSPS**,
  not 2.7 MSPS.
- ~2.7 MSPS per ADC is only approached at reduced resolution (10-bit:
  ~2.77 MSPS at 36 MHz with 3-cycle sampling) or by out-of-spec ADC clocking.
  The 2.7 MHz number must not be treated as a 12-bit datasheet guarantee until
  measured.
- "Use all ADCs" can mean two distinct modes supported by the F7 HAL:
  - `ADC_TRIPLEMODE_REGSIMULT`: ADC1+ADC2+ADC3 sample three channels
    simultaneously at the per-ADC rate (theoretical 3 × 2.4 = 7.2 MSPS total).
  - `ADC_TRIPLEMODE_INTERL`: ADC1+ADC2+ADC3 interleave one channel, giving a
    theoretical **7.2 MSPS aggregate** at 36 MHz (or 5.4 MSPS at the current
    27 MHz ADC clock).
- Reaching 36 MHz at the current 216 MHz/108 MHz APB2 setup is impossible with
  the `/2, /4, /6, /8` prescalers; one path is a lower SYSCLK/APB2 profile
  (for example SYSCLK 144 MHz, APB2 72 MHz, ADC `/2` = 36 MHz), or an
  out-of-spec `/2` overclock at 54 MHz as a separate experiment.

### Transport and CPU ceilings

100BASE-TX Ethernet and the current fixed-size protocols become first-order
limits before the ADC in several modes:

| Mode | Raw payload | Approx. wire rate | Feasible on 100 Mbps raw? |
|---|---:|---:|---|
| 2 ch × 1.0 MSPS | 4.0 MB/s (32 Mbit/s) | ~35 Mbit/s | Yes (verified) |
| 2 ch × 1.8 MSPS | 7.2 MB/s (57.6 Mbit/s) | ~63 Mbit/s | Likely; must test |
| 2 ch × 2.4 MSPS | 9.6 MB/s (76.8 Mbit/s) | ~84 Mbit/s | Borderline; must test |
| 2 ch × 2.7 MSPS | 10.8 MB/s (86.4 Mbit/s) | ~94+ Mbit/s | Very unlikely sustained |
| 3 ch × 2.4 MSPS | 14.4 MB/s (115.2 Mbit/s) | >120 Mbit/s | No raw; needs on-board FFT/burst |
| 1 ch × 7.2 MSPS interleaved | 14.4 MB/s (115.2 Mbit/s) | >120 Mbit/s | No raw; needs on-board FFT/burst |

Notes:

- Raw v7 carries 256 frames/packet with a 32-byte header (1024 B payload for
  2 channels); packet rate at 2.4 MSPS/ch is 9375 packets/s.
- The 64-block ring is 16,384 frames, i.e. ~16.4 ms margin at 1 MSPS, ~6.8 ms
  at 2.4 MSPS, and ~2.3 ms at 7.2 MSPS total samples. Loop latency, DMA copy
  load and FFT work must be measured.
- PA4 DAC test tone tops out at 31.25 kHz. Validating Nyquist-range response,
  aliasing and interleaving spurs needs an external signal generator (and
  ideally a scope/clock reference) capable of at least ~1.35 MHz, preferably
  ≥4 MHz for triple-interleaved measurements.

## Single-channel high-rate track (recommended first)

For pushing the sample-rate ceiling, **one channel is the more suitable
configuration**:

- It halves raw bandwidth versus two channels (2 B/sample instead of 4 B/sample
  for 16-bit data), leaving more of the 100 Mbps link and CPU for rate.
- It avoids the 2-channel pair packing in DMA/CDR and lets ADC1+ADC2 (dual
  interleaved) or ADC1+ADC2+ADC3 (triple interleaved) multiply the effective
  sample rate of one input.
- The trade-off is loss of simultaneous CH0/CH1 phase, ratio and skew; keep the
  existing dual-channel modes for simultaneous two-channel work and treat
  single-channel interleaved as a separate high-speed spectrum mode.

Estimated single-channel 16-bit raw ceilings (12-bit ADC, 3-cycle sample):

| Mode | ADC clock | Aggregate rate | Payload | 100 Mbps raw viability |
|---|---:|---:|---:|---|
| Dual interleaved (ADC1+2) | 27 MHz | 3.6 MSPS | 57.6 Mbit/s | Good with efficient packets |
| Dual interleaved (ADC1+2) | 36 MHz | 4.8 MSPS | 76.8 Mbit/s | Likely with MTU-sized packets |
| Triple interleaved (ADC1+2+3) | 27 MHz | 5.4 MSPS | 86.4 Mbit/s | Borderline; needs MTU packets/tuning |
| Triple interleaved (ADC1+2+3) | 36 MHz | 7.2 MSPS | 115.2 Mbit/s | **No** for sustained 16-bit raw |

Triple interleaving also introduces offset/gain/timing-mismatch spurs between
the three ADCs; the trial must measure them (and note any calibration needed)
before treating interleaved data as a clean spectrum.

## If the LAN is the limit: compression / reduction options

Yes, the stream can be reduced, but each method trades something:

1. **On-board FFT/decimation (preferred for continuous spectrum):** compute
   the spectrum on the MCU (existing v9-style analyzer) and send only
   magnitudes/phase at 1–50 fps. Bandwidth drops to well under 1 Mbit/s even
   at 7.2 MSPS, but only spectrum frames are available (no continuous raw
   waveform). The analyzer/ring/protocol need a single-channel or wider-rate
   path.
2. **12-bit packing:** ADC samples are 12-bit but currently carried as 16-bit.
   Packing to 12 bits saves 25% bandwidth (7.2 MSPS = 86.4 Mbit/s payload
   instead of 115.2 Mbit/s). It still needs MTU-sized packets/CPU bit-packing
   at M7 rates, and ~7.2 MSPS remains borderline on 100 Mbps.
3. **Larger packet/block size:** current 256-frame blocks are efficient for
   2 channels (1024 B payload) but small for 1 channel (512 B). Using closer
   to MTU-size payloads (e.g. ~720 single-channel frames/1440 B at 16-bit)
   removes most header/preamble overhead; at 5.4 MSPS this moves the wire rate
   toward ~92 Mbit/s (still tight; not enough for 7.2 MSPS 16-bit). This needs
   a trial protocol block-size change.
4. **Burst capture / decimation:** capture a finite buffer in RAM and transmit
   it slower, or keep every Nth sample/block for a provisional raw stream.
   Good for quick characterization, not continuous monitoring.
5. **Lossless generic compression (zip/delta/entropy):** not attractive for
   continuous ADC noise at 5–7 MSPS; noise is high-entropy and CPU/RAM cost is
   high on the M7. Prefer on-board FFT, 12-bit packing, or larger packets.
6. **Reduce channels / lower rate:** use a single channel (already a 2× cut) or
   lower sample rate when full raw waveform is required.

## New trial board observation

`probe.cmd` originally showed one connected NUCLEO-F746ZG ST-LINK on virtual
COM port **COM7** with MBED drive `E:`. It was flashed with trial firmware at
`192.168.1.61` (current trial IP) while release/default remains `.60`. Serial
numbers and MAC addresses are intentionally not recorded in public docs.

## Goals

1. Establish the real sustained 12-bit dual-channel ceiling with the current
   27 MHz ADC clock (expect up to 1.8 MSPS/ch) and whether 2.4 MSPS/ch works
   with a 36 MHz ADC clock profile.
2. Determine whether the 2.7 MHz figure is achievable at 12-bit, only at lower
   resolution, only via overclock, or not at all.
3. Validate ADC3 and both triple-ADC modes on this NUCLEO board, including DMA
   packing, pin mapping, interleave spurs and effective ENOB.
4. Prioritize a **single-channel high-speed track** (dual/triple interleaved) to
   raise the usable ceiling without the 2-channel LAN burden, and evaluate
   bandwidth-reduction options (on-board FFT, 12-bit packing, larger packets,
   burst/decimation) when the LAN is the bottleneck.
5. Measure the end-to-end limits including Ethernet, LwIP, ring margin, CPU
   load and on-board FFT/decimation options.
6. Leave production release firmware defaults untouched; gate all trial
   controls behind an explicit trial build.

## Non-goals

- No M5 analog front end, protection or anti-alias filter work (suspended).
- No production protocol/rate expansion until the trial reports results and a
  follow-up decision is made.
- No shipping of overclocked ADC operation; overclock is an isolated,
  clearly-labeled experiment only.

## Folder contents

- [PLAN.md](PLAN.md) — phased bench plan, test matrix and decision gates.
- [RESULTS.md](RESULTS.md) — measured bench results, verdicts and pending
  signal-generator checks.
- OpenSpec trial change archived:
  `openspec/changes/archive/2026-12-23-trial-adc-physical-limits/`.
- HF GUI: `stm32-spectrum hf` / `python -m stm32spectrum.gui.spectrum_hf_app` /
  `STM32-Spectrum-HF.exe`; GUI refinements archived as
  `openspec/changes/archive/2026-12-23-add-single-channel-hf-gui/` and
  `openspec/changes/archive/2026-12-23-refine-spectrum-gui-usability/`.
- Trial bench tool: `tools/adc_limit_trial.py`.
- Build: `build.cmd -Trial` (and `flash.cmd -Trial -BoardIp 192.168.1.61`);
  HF variant: `build.cmd -Hf` / `flash.cmd -Hf -BoardIp 192.168.1.61`.
