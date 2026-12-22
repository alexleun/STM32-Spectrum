# STM32-Spectrum — technical plan

This repository is a private **dual-channel simultaneous-sampling spectrum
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
| Spectrum transport | protocol v8 (`FORMAT SPECTRUM`), 16 B chunk header + planar CH0/CH1 `uint16` dBFS magnitudes, ≤1072 B datagram |
| On-board analyzer | 1024/2048/4096-point real FFT (default 4096), Hann/Blackman-Harris/flat-top, DC removal, exponential average 1-64, target 1-50 fps, `(dBFS+120)*256` encoding |
| Queue | 64-block drop-newest SPSC ring with drop/error counters |
| Test signal | PA4 DAC1_OUT1 generator, 1 Hz-31.25 kHz, off by default |
| Board IP | `192.168.1.60` default (coexists with STM32-DAQ `.50`) |
| Host | standard-library v7/v8 protocol/client plus Windows 11 PySide6 desktop spectrum GUI (`daq spectrum`) |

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

### Input analog front end (M5)

Raw NUCLEO pins are 0-3.3 V unipolar with no buffer, anti-alias filter or
protection. A real spectrum analyzer needs AC coupling/biasing (~1.65 V),
low-impedance op-amp driver, anti-alias low-pass below Nyquist, input
attenuation/protection and clean grounding. 12-bit ideal SNR is ~74 dB; board
noise/VREF limits dynamic range. VREFINT is available for gain calibration.

### On-board analyzer and desktop GUI (M4)

The analyzer runs in firmware (`spectrum_analysis.c`) so a low-power host only
renders results:
- windowed real FFT per channel on simultaneous sample windows; DC mean removed
  before the window; coherent-gain normalization relative to a 2048-count sine;
- Hann / Blackman-Harris / flat-top windows; exponential averaging in linear
  amplitude; 1-50 fps window decimation;
- protocol v8 chunking (≤256 bins per channel per datagram) with self-describing
  frame metadata; raw v7 stays selectable for debug/bench checks;
- Windows 11 PySide6 desktop GUI (`stm32daq.gui.spectrum_app`, `daq spectrum`):
  dual-channel overlay, dBFS/dBc scale, linear/log frequency, span/zoom,
  peak/THD/cursor readouts, CH0/CH1 waterfall, rate/FFT/window/avg/fps controls.
  Raspberry Pi host development is intentionally deferred.

## 3. Milestones

- **M0 — Fork:** done.
- **M1 — New-board bring-up:** done on the new NUCLEO-F746ZG.
- **M2 — Dual-channel simultaneous capture:** done; 100 kSPS/ch, protocol v7,
  TIM2 TRGO, circular DMA, common-tone skew +0.0002 µs, 0 drops/invalid.
- **M2 restructure:** done; spectrum-only firmware boots directly into the
  spectrum path; inherited firmware DAQ code/tools/docs/specs removed.
- **M4 host cleanup:** done; host reduced to spectrum-only protocol v7/v8
  client/math, PySide6 spectrum GUI, spectrum CLI and spectrum packaging/tests.
- **M3 — Higher rates:** done; 100/200/500 kSPS and 1 MSPS raw streaming
  bench-verified (0 drops, skew ~0 µs), 216 MHz clock, 31.25 kHz PA4 tone.
- **M4 — On-board spectrum engine + desktop GUI:** implemented; on-board
  windowed FFT/averaging/dBFS, compact protocol v8, Windows 11 PySide6 GUI;
  raw v7 remains the selectable default. Bench evidence recorded in the
  OpenSpec change `add-onboard-spectrum-and-gui`.
- **M5 — Analog front end:** buffered/AC-coupled/anti-aliased input board or
  breadboard prototype; measure bandwidth, noise, SFDR/ENOB, aliasing.

## 4. Key design decisions

- **Pin pair:** CH0=A0/PA3 (IN3), CH1=A1/PC0 (IN10) — adjacent on the Arduino
  analog header and confirmed shared by ADC1 and ADC2.
- **Hardware trigger:** TIM2 TRGO update into ADC1 `T2_TRGO` rising; verified on
  hardware (no software SWSTART or TIM2 update ISR).
- **Block/transport:** 256 frames × 2 ch × 2 B = 1024 B payload, 1056 B v7
  datagram; 64-block ring (~16 ms margin at 1 MSPS). Spectrum mode uses
  protocol v8 chunks (≤256 bins/channel) and the on-board analyzer config;
  boot default stays raw v7.
- **Analyzer defaults:** 4096-point Hann FFT, exponential average 4, target
  15 fps, dBFS relative to 2048 counts, floor -120 dBFS (uint16 scale 256).
- **Sample timings:** 15-cycle sample (27 cycles = 1.0 µs at 27 MHz ADC clock)
  for 100/200/500 kSPS; 3-cycle sample (15 cycles = 0.556 µs) for 1 MSPS.
- **Clock:** 216 MHz SYSCLK (PLL M4/N216/P2/Q9, overdrive, scale 1, 7 WS,
  I-cache); APB1 54 MHz (TIM2 108 MHz), APB2 108 MHz; ADC clock 27 MHz (PCLK2/4).
- **Boot behavior:** spectrum is the only acquisition mode; no MODE command.
- **Board IP default:** `192.168.1.60` so a STM32-DAQ board at `.50` can share
  the LAN.
