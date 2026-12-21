# STM32-Spectrum — initial technical plan

This repository is a private startup fork of `STM32-DAQ`, intended to become a
**dual-channel simultaneous-sampling spectrum analyzer** on the NUCLEO-F746ZG
(STM32F746ZGT6, Cortex-M7). The inherited DAQ firmware/host baseline is kept
working as the bring-up and verification reference while the spectrum path is
developed.

## 1. What the inherited project does today

| Item | Inherited STM32-DAQ baseline |
|---|---|
| Board | NUCLEO-F746ZG, STM32F746ZGT6, LQFP144 |
| ADC path | ADC1 (8 ranks) + ADC3 (9 ranks), 12-bit, sequential scans |
| Trigger | TIM2 10 kHz; `SWSTART` written from the TIM2 ISR |
| Channels | 17: A0-A14, VREFINT, temperature + 16 DIO bits |
| Per-channel rate | 10 kSPS (selectable 10/5/2/1 kSPS in the host overlay) |
| Nyquist per channel | 5 kHz at 10 kSPS |
| Channel-to-channel skew | ~2 µs between ADC1 and ADC3 (sequential starts) |
| Block | 40 frames; 1472-byte UDP datagram, 250 packets/s |
| Stream bandwidth | ~0.35 MB/s payload (~2.8 Mbit/s), 100BASE-TX |
| Host | Python/PySide6 live trend, trigger capture, CSV/`.daq` logs, offline viewer |

The inherited limit is the **17-channel scan + software trigger path**, not the
ADC itself. At 10 kSPS the system is a general-purpose DAQ, not yet a
spectrum-analyzer front end.

## 2. What the STM32F746 hardware can do higher

### ADC sampling

STM32F746 has ADC1/ADC2/ADC3, each 12-bit, with an ADC clock up to **36 MHz**
(already used in this project as PCLK2/2). A 12-bit conversion takes 12 cycles
plus the selected sampling time:

| Sampling time | Cycles/conversion | Max rate at 36 MHz | Notes |
|---:|---:|---:|---|
| 3 cycles | 15 | 2.40 MSPS | fast channels, low source impedance required |
| 15 cycles | 27 | 1.33 MSPS | current external-channel setting |
| 28 cycles | 40 | 900 kSPS | better source-impendance tolerance |
| 56 cycles | 68 | 529 kSPS | |
| 84 cycles | 96 | 375 kSPS | |
| 144 cycles | 156 | 231 kSPS | conservative analog settling |
| 480 cycles | 492 | 73 kSPS | internal slow channels |

The F746 supports ADC multi-modes including **dual regular simultaneous**
(ADC1 master + ADC2 slave, and ADC1+ADC3 variants) and triple regular
simultaneous. In dual simultaneous mode both channels sample the same instant
under one trigger, instead of the inherited sequential `SWSTART` order.

Approximate **per-channel** ceilings:

- **Theoretical ADC ceiling:** ~2.4 MSPS/channel in dual simultaneous mode
  (3-cycle sampling at 36 MHz), i.e. ~1.2 MHz Nyquist — but only with a
  very-low-impedance driver and careful board layout.
- **Practical first targets:** 100-500 kSPS/channel (50-250 kHz Nyquist), with
  15-56 cycle sampling; this is far above the previous 20 kHz dual-channel
  project and is a realistic reliable continuous-streaming target.
- **Stretch target:** 1 MSPS/channel (500 kHz Nyquist); requires low sampling
  cycles, optimized DMA/ring/UDP path, and verification of ENOB/noise.
- **Experimental edge:** ~2 MSPS/channel; 100BASE-TX payload is ~64 Mbit/s
  before UDP/IP/Ethernet overhead and LwIP packet-rate overhead, so this is not
  a continuous-streaming promise without careful packetization/benchmarking.

The **ADC is not the only limit**:

- **Input analog front end:** the NUCLEO headers expose raw ADC pins, 0-3.3 V
  unipolar, no buffer, no anti-alias filter, no protection, no PGA. For a real
  spectrum analyzer add AC coupling/biasing (e.g. mid-scale 1.65 V), a
  low-impedance op-amp driver, an anti-alias low-pass filter below Nyquist, and
  input attenuation/protection. Without that, practical bandwidth, distortion
  and alias rejection are limited by the source and wiring, not the ADC clock.
- **12-bit resolution:** ideal quantization SNR is about 74 dB; board noise
  (~1 count RMS measured on the DAQ baseline) and driver/reference noise reduce
  effective dynamic range. Use windowing, coherent sampling or averaging where
  appropriate.
- **VREF/VDDA:** the NUCLEO uses VDDA as the ADC reference; ratiometric VREFINT
  is available for gain calibration. Absolute amplitude accuracy depends on the
  3.3 V rail and board noise.
- **CPU/clock:** the inherited firmware runs SYSCLK at 72 MHz. Raising toward
  216 MHz gives more headroom for networking/DSP, while the ADC clock stays at
  its 36 MHz maximum.
- **100BASE-TX + LwIP:** payload rate for two 16-bit channels is `4 * Fs`
  bytes/s: ~0.4 MB/s at 100 kSPS, ~2 MB/s at 500 kSPS, ~4 MB/s at 1 MSPS,
  ~8 MB/s at 2 MSPS. Packet count matters: smaller blocks multiply UDP/LwIP
  interrupts. Favor larger blocks (e.g. 512-2048 frame pairs per packet or
  multi-packet bursts), a larger SPSC ring, and host-side buffering.
- **Trigger timing:** at 100 kSPS+ a timer update ISR writing `SWSTART` is not
  the right architecture. Use hardware timer trigger (TIM2 TRGO/EXTSEL) into
  the dual ADC, continuous DMA circular buffers, and validate the trigger route
  on the actual board (the inherited `.ioc` documented that a previous TRGO
  attempt did not trigger and was replaced by SWSTART).

### Pin/channel choice for dual-channel mode

Several NUCLEO analog header pins map to ADC1/ADC2/ADC3 shared channels:
`PA3` (A0, ADC123_IN3), `PC0` (A1, ADC123_IN10), `PC3` (A2, ADC123_IN13),
`PA5` (A6, ADC12_IN5), `PA6` (A7, ADC12_IN6), `PB1` (A8, ADC12_IN9), and
`PC2` (A9, ADC123_IN12). A dual ADC1+ADC2 simultaneous pair can be assigned
from pins that reach both converters; verify exact CubeMX channel assignment
and header availability before wiring. Avoid RMII pins (notably PA7) and the
shared serial/LED pins.

## 3. Proposed architecture

### Firmware (spectrum mode)

1. **Bring-up baseline:** keep the inherited DAQ build/flash/monitor flow and
   board identification (`fetch-deps.cmd`, `build.cmd`, `flash.cmd`,
   `monitor.cmd`, `daq check`/`demo`) working on the new board.
2. **Dual simultaneous ADC acquisition:**
   - CubeMX: ADC1 master + ADC2 slave in regular simultaneous mode, or the
     verified equivalent pair; one/two channel ranks each; hardware timer
     trigger; DMA access in multi-mode; circular half/full buffers.
   - Sample rates: presets starting at 100/200/500 kSPS, then 1 MSPS target;
     sample time selected per preset and checked against the scan budget.
   - Blocks: larger 2-channel blocks (e.g. 512/1024/2048 pairs) with a
     matching SPSC ring and dropped/overflow counters.
   - Use an `Acq`/`SpectrumAcq` module that produces paired `(ch0, ch1)` u16
     frames; keep the inherited 17-channel DAQ path available until the
     spectrum path is bench-proven.
3. **Protocol/transport:** either add a dedicated spectrum mode/version to the
   UDP protocol or a new compact stream/control command set; document the
   magnitude/scale/timestamp/CRC fields before wiring host code. Keep
   deterministic block boundaries and host-side sequence/gap checks.
4. **Optional services:** input config? external trigger? calibration VREFINT
   readout, board temperature, test waveform (PA4 DAC can remain a built-in
   signal source for loopback/FFT self-test).

### Host application (spectrum UI)

1. Keep the existing `stm32daq` host core/CLI/conda-free standard-library
   discipline; reuse the simulator/transport patterns.
2. Add a **dual-channel spectrum window**:
   - time-domain view for both channels (simultaneous samples, alignment);
   - FFT magnitude (dBFS/dBc), selectable window (Hann/Blackman-Harris/flat-top),
     averaging, linear/log frequency display, Nyquist/alias markers;
   - channel overlay, difference/ratio/phase where useful, peak/THD markers;
   - frequency span/zoom, RBW/bin readout, sample-rate/FFT-size controls;
   - waterfall/sonogram history and CSV/`.daq` capture/export later.
3. Simulator model: add tone/noise/dual-tone/sweep generation at the configured
   spectrum rate so UI/FFT tests run without hardware.
4. Automated tests: FFT frequency/amplitude accuracy with synthetic tones,
   window/leakage tests, dual-channel alignment/skew tests, UDP block/sequence
   tests, simulator end-to-end capture tests.

## 4. Milestones / first startup sequence

- **M0 — Startup (this repository):** private fork created; baseline builds
  and tests pass; plan/roadmap written; new board identity recorded.
- **M1 — Hardware bring-up:** run `fetch-deps.cmd`, build/flash inherited
  baseline on the new NUCLEO-F746ZG, confirm `HELLO`, serial monitor, Ethernet
  stream, and `daq check` with a loopback/DAC signal; document ST-LINK/COM/MAC.
- **M2 — Dual-channel simultaneous capture:** CubeMX ADC1+ADC2 regular
  simultaneous + timer trigger + DMA; stream paired blocks at 100 kSPS; verify
  zero sample skew with a common test tone and no dropped blocks.
- **M3 — Higher rates:** 200/500 kSPS presets, packet/ring optimization,
  throughput/CPU/jitter measurements; stretch 1 MSPS; document limits.
- **M4 — Spectrum host UI:** FFT engine/window/averaging/peak readouts,
  dual-channel overlay/difference/phase, simulator tests, screenshot/docs.
- **M5 — Analog front end:** AC-coupled/buffered/anti-aliased input board or
  breadboard prototype; measure bandwidth, noise, SFDR/ENOB, aliasing.
- **M6 — Capture/export + polish:** spectrum data logging, metadata, viewer
  integration, docs, release packaging.

## 5. Decisions needed before M2/M4

- Target frequency span and minimum resolution bandwidth / FFT size.
- Input signal range (single-ended vs differential, AC/DC coupling, impedance).
- Required channels: two analog only, or also DIO/external trigger.
- Continuous real-time spectrum vs block capture; host OS/performance target.
- Whether to retain the inherited 17-channel DAQ mode alongside spectrum mode
  or create a dedicated spectrum protocol from the start.
