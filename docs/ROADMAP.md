# STM32-Spectrum roadmap / backlog

Private startup fork of `STM32-DAQ` for a dual-channel simultaneous-sampling
spectrum analyzer on NUCLEO-F746ZG (STM32F746ZGT6). See
[SPECTRUM_PLAN.md](SPECTRUM_PLAN.md) for the hardware capability study and
architecture; the inherited DAQ baseline (v0.2.2) remains the bring-up and
regression reference.

## Inherited baseline

- **Inherited from STM32-DAQ v0.2.2:** 17-channel 10 kSPS analog scan
  (ADC1+ADC3), protocol v6 with synchronous DIO, shared clock, PA4 signal
  generator, triggered capture, Windows PySide6 host/CLI, CSV/`.daq` logging
  and offline capture viewer. Host tests pass in this fork.
- **Current limitation:** 10 kSPS per channel (5 kHz Nyquist), sequential
  ADC1/ADC3 starts (~2 µs skew), 72 MHz SYSCLK, software `SWSTART` trigger,
  no analog front end/anti-alias filter.

## Spectrum backlog (suggested order)

### 1. New-board baseline bring-up — next
Run `fetch-deps.cmd`, `build.cmd`, `flash.cmd`, `monitor.cmd`, `daq info` and
`daq check`/Demo on the new STM32F746 board; record probe/COM/MAC/board identity
in private notes; confirm the inherited host tests and a short UDP capture.

### 2. Dual-channel simultaneous ADC capture — next
Configure ADC1+ADC2 regular simultaneous mode (or verified equivalent) with a
hardware timer trigger and circular DMA. Start at **100 kSPS/channel** (50 kHz
Nyquist), paired blocks, SPSC ring, dropped-block accounting, and a loopback
self-test with the PA4 DAC/common test tone to prove zero sample skew.

### 3. Higher-rate streaming — planned
Add selectable rate presets (100/200/500 kSPS, stretch **1 MSPS/channel**) with
sampling-time/scan-budget checks; optimize block size, UDP packetization, ring
depth and LwIP pbuf path. Benchmark CPU, packet loss, jitter and effective
bandwidth. Treat 2 MSPS/channel as an experimental edge (~64 Mbit/s payload on
100BASE-TX before overhead).

### 4. Host dual-channel spectrum UI — planned
Add FFT/spectrum analysis to the private host application: time-domain view,
Hann/Blackman-Harris/flat-top windows, dBFS/dBc magnitude, averaging, RBW/span,
peak/THD markers, dual-channel overlay/difference/phase, waterfall history, and
spectrum CSV/`.daq` export. Use simulator-generated tones for CI tests.

### 5. Analog front end — planned
Design/breadboard AC-coupled or bipolar input conditioning: mid-rail bias,
low-impedance op-amp buffer, anti-alias low-pass filter below Nyquist, input
attenuation/protection, and clean grounding. Characterize noise, bandwidth,
SFDR/ENOB, aliasing and amplitude calibration (VREFINT).

### 6. Optional future features — planned
External trigger/clock input, sweep/peak-hold, harmonic/distortion analysis,
multi-board phase coherence, database/Parquet export, and dedicated spectrum
firmware/host packaging.

## Notes

- Each milestone becomes an OpenSpec change in `openspec/changes/<name>/`,
  implemented, tested and archived with specs synced.
- Firmware/ADC changes must be verified on the new board; host-only work can be
  developed and tested against the simulator first.
- Keep probe serial numbers, MAC addresses, LAN captures and personal paths out
  of any future public release of this repository.
