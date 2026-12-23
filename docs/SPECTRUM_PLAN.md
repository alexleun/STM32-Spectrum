# STM32-Spectrum — technical plan

This repository is an open-source **dual-channel simultaneous-sampling spectrum
analyzer** on the NUCLEO-F746ZG (STM32F746ZGT6, Cortex-M7). The inherited
17-channel STM32-DAQ baseline was the bring-up reference; once the spectrum path
was bench-proven the DAQ mode and its modules/tools/docs were removed.

## 1. Current baseline (M4)

| Item | Value |
|---|---|
| Board | NUCLEO-F746ZG, STM32F746ZGT6, LQFP144 |
| Channels | CH0 = A0/PA3 (ADC1+ADC2 IN3), CH1 = A1/PC0 (ADC1+ADC2 IN10) |
| ADC path | ADC1 master + ADC2 slave, regular simultaneous, 12-bit |
| Trigger | TIM2 TRGO update, **100/200/500 kSPS or 1 MSPS** per channel, no update ISR |
| DMA | DMA2 Stream 0 / Channel 0 circular, 32-bit words from `ADC->CDR` |
| Sample time | 15 cycles (≤500 kSPS), 3 cycles (1 MSPS), 27 MHz ADC clock (PCLK2/4) |
| SYSCLK | **216 MHz** (PLL M4/N216/P2/Q9, scale 1, overdrive, 7 WS, I-cache) |
| Block | 256 frames interleaved `(CH0, CH1)` u16 = 1024 B |
| Raw transport | protocol v7 (boot default), 32 B header + 1024 B payload, CRC-16, 1056 B datagram |
| Spectrum transport | protocol v9 (`FORMAT SPECTRUM`), 16 B chunk header + planar CH0/CH1 `uint16` dBFS magnitudes + int16 CH1-CH0 phase, ≤1200 B datagram (v8 magnitude-only accepted by host) |
| On-board analyzer | 1024/2048/4096-point real FFT (default 4096), Hann/Blackman-Harris/flat-top, DC removal, exponential average 1-64, target 1-50 fps, `(dBFS+120)*256` encoding |
| Queue | 64-block drop-newest SPSC ring with drop/error counters |
| Test signal | PA4 DAC1_OUT1 generator, 1 Hz-31.25 kHz, off by default |
| Board IP | `192.168.1.60` default (coexists with STM32-DAQ `.50`) |
| Host | standard-library v7/v8/v9 protocol/client plus Windows 11 PySide6 desktop spectrum GUI (`stm32-spectrum spectrum`) |

M3 measured (PA4 31.25 kHz tone on A0+A1): 100 kSPS 391.3 pps / 100.17
kSPS/ch; 200 kSPS 781.7 pps / 200.12 kSPS/ch; 500 kSPS 1953.7 pps / 500.15
kSPS/ch; 1 MSPS (5 s) 3905.9 pps / 999.92 kSPS/ch; all 0 invalid, 0 drops,
skew within ±0.0004 µs.

## 2. Higher-rate capability

Current 216 MHz SYSCLK gives APB2 = 108 MHz; ADC prescaler /4 yields a 27 MHz
ADC clock (≤36 MHz limit). 12-bit conversion is 12 cycles plus sampling time:

| Sampling time | Cycles/conv | Max rate at 27 MHz | Notes |
|---:|---:|---:|---|
| 3 | 15 | 1.80 MSPS | used for 1 MSPS; low source impedance required |
| 15 | 27 | 1.00 MSPS | used for 100/200/500 kSPS |
| 28 | 40 | 675 kSPS | more tolerant of source impedance |
| 56 | 68 | 397 kSPS | |
| 84 | 96 | 281 kSPS | |
| 144 | 156 | 173 kSPS | conservative settling |

- **M3 achieved:** 100/200/500 kSPS and 1 MSPS/channel bench-verified with 0
  drops using 15-cycle sampling (≤500 kSPS) and 3-cycle sampling (1 MSPS).
- **Theoretical ceiling (current clock):** ~1.8 MSPS/channel (900 kHz Nyquist)
  with 3-cycle sampling; at 1.8 MSPS raw payload is ~57.6 Mbit/s before
  UDP/IP/Ethernet overhead. Beyond raw v7 streaming this needs on-board FFT.
- **Payload:** two 16-bit channels = `4 * Fs` bytes/s: 0.4 MB/s at 100 kSPS,
  2 MB/s at 500 kSPS, 4 MB/s at 1 MSPS. Block size must keep a UDP datagram
  below the 1500-byte Ethernet MTU (256 frames = 1024 B payload).

### ADC physical-limit trial findings (2026-12-23, trial-only build)

Opt-in `SPECTRUM_TRIAL_LIMITS=1` mode measured on the trial NUCLEO board
(`docs/adc_limit_trial/RESULTS.md`):

- **12-bit per-ADC max:** 36 MHz ADC clock (144 MHz SYSCLK/72 MHz APB2/div2)
  gives 2.4 MSPS per ADC; `RATE 2700000` is rejected at 12-bit. 10-bit at the
  same clock accepts 2.6667 MSPS (nearest TIM2 period), not 2.7 MSPS 12-bit.
- **Raw path bottleneck:** with 1024-byte raw v7 packets the cooperative loop /
  LwIP ceiling is ~4–5 kpps (~1.0 MSPS/ch clean; 1.2–2.4 MSPS/ch drop). This is
  a firmware/loop limit before the 100 Mbps line rate.
- **Single-channel interleaved + on-board FFT/decimation:** ADC1+2 dual
  interleaved and ADC1+2+3 triple interleaved work; with FFT 1024, 3.6 MSPS
  (27 MHz) and 5.4 MSPS (27 MHz) run at ~15 fps with negligible drops, 4.8 MSPS
  (36 MHz) is near-clean, and 7.2 MSPS (36 MHz/144 MHz CPU) is CPU/loop-limited.
- **Triple regular simultaneous:** 3-channel mode works (`channels=3,
  frames=168`, payload 1008 B); at 1.8 MSPS/ch raw it exceeds the loop/LAN
  budget and drops.
- Signal-based ordering/spur/ENOB/response checks and the optional out-of-spec
  overclock remain pending.

### Input analog front end (M5) — suspended

Status: **suspended 2026-12-23** (hardware development deferred; current focus
is the ADC/board physical-limit trial in
[docs/adc_limit_trial/README.md](adc_limit_trial/README.md)).

Raw NUCLEO pins are 0-3.3 V unipolar with no buffer, anti-alias filter or
protection. A real spectrum analyzer needs AC coupling/biasing (~1.65 V),
low-impedance op-amp driver, anti-alias low-pass below Nyquist, input
attenuation/protection and clean grounding. 12-bit ideal SNR is ~74 dB; board
noise/VREF limits dynamic range. VREFINT is available for gain calibration.
Requirements, breadboard topology/BOM and characterization plan are in
[docs/AFE_M5.md](AFE_M5.md).

### On-board analyzer and desktop GUI (M4)

The analyzer runs in firmware (`spectrum_analysis.c`) so a low-power host only
renders results:
- windowed real FFT per channel on simultaneous sample windows; DC mean removed
  before the window; coherent-gain normalization relative to a 2048-count sine;
- Hann / Blackman-Harris / flat-top windows; exponential averaging in linear
  amplitude; 1-50 fps window decimation;
- protocol v9 chunking (≤192 bins per channel per datagram, up to 1200-byte
  datagrams) with self-describing frame metadata and instantaneous CH1-CH0
  phase; protocol v8 magnitude-only chunks remain accepted by the host; raw v7
  stays selectable for debug/bench checks;
- Windows 11 PySide6 desktop GUI (`stm32spectrum.gui.spectrum_app`, `stm32-spectrum spectrum`):
  dual-channel overlay, dBFS/dBc scale, linear/log frequency, custom
  Start/Stop frequency range, dockable setup panel, menus/toolbar, crosshair
  cursor, markers, hold/average traces, waterfall/phase plots and
  rate/FFT/window/avg/fps controls. Raspberry Pi host development is
  intentionally deferred.

## 3. Milestones

- **M0 — Fork:** done.
- **M1 — New-board bring-up:** done on the new NUCLEO-F746ZG.
- **M2 — Dual-channel simultaneous capture:** done; 100 kSPS/ch, protocol v7,
  TIM2 TRGO, circular DMA, common-tone skew +0.0002 µs, 0 drops/invalid.
- **M2 restructure:** done; spectrum-only firmware boots directly into the
  spectrum path; inherited firmware DAQ code/tools/docs/specs removed.
- **M4 host cleanup:** done; host reduced to spectrum-only protocol v7/v8/v9
  client/math, PySide6 spectrum GUI, spectrum CLI and spectrum packaging/tests.
- **M3 — Higher rates:** done; 100/200/500 kSPS and 1 MSPS raw streaming
  bench-verified (0 drops, skew ~0 µs), 216 MHz clock, 31.25 kHz PA4 tone.
- **M4 — On-board spectrum engine + desktop GUI:** done and bench-verified;
  on-board windowed FFT/averaging/dBFS, protocol v9 with phase, Windows 11
  PySide6 GUI; raw v7 remains the selectable boot default. Bench evidence is
  recorded in the archive and README/RELEASE_NOTES.
- **M5 — Analog front end:** **suspended** (2026-12-23); hardware prototype,
  protection/anti-alias front end and characterization are deferred.
- **ADC physical-limit trial (M6 candidate):** planning; dual-channel ceiling
  at 27/36 MHz ADC clock, ADC1+ADC2+ADC3 triple modes, 2.7 MHz claim and
  transport/CPU limits. See [docs/adc_limit_trial/PLAN.md](adc_limit_trial/PLAN.md).

## 4. Key design decisions

- **Pin pair:** CH0=A0/PA3 (IN3), CH1=A1/PC0 (IN10) — adjacent on the Arduino
  analog header and confirmed shared by ADC1 and ADC2.
- **Hardware trigger:** TIM2 TRGO update into ADC1 `T2_TRGO` rising; verified on
  hardware (no software SWSTART or TIM2 update ISR).
- **Block/transport:** 256 frames × 2 ch × 2 B = 1024 B payload, 1056 B v7
  datagram; 64-block ring (~16 ms margin at 1 MSPS). Spectrum mode uses
  protocol v9 chunks (≤192 bins/channel with phase) and the on-board analyzer
  config; protocol v8 remains accepted by the host; boot default stays raw v7.
- **Analyzer defaults:** 4096-point Hann FFT, exponential average 4, target
  15 fps, dBFS relative to 2048 counts, floor -120 dBFS (uint16 scale 256).
- **Sample timings:** 15-cycle sample (27 cycles = 1.0 µs at 27 MHz ADC clock)
  for 100/200/500 kSPS; 3-cycle sample (15 cycles = 0.556 µs) for 1 MSPS.
- **Clock:** 216 MHz SYSCLK (PLL M4/N216/P2/Q9, overdrive, scale 1, 7 WS,
  I-cache); APB1 54 MHz (TIM2 108 MHz), APB2 108 MHz; ADC clock 27 MHz (PCLK2/4).
- **Boot behavior:** spectrum is the only acquisition mode; no MODE command.
- **Board IP default:** `192.168.1.60` so a STM32-DAQ board at `.50` can share
  the LAN.
