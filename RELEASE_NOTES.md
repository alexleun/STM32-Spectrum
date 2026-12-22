# STM32-Spectrum — M4 release notes (firmware 1.2.0)

Dual-channel simultaneous-sampling spectrum analyzer firmware for the
**NUCLEO-F746ZG** (STM32F746ZGT6, Cortex-M7) with on-board FFT analysis,
Ethernet/UDP raw and spectrum streams, a PA4 test-tone generator, and a
Windows 11 PySide6 desktop spectrum GUI.

## Firmware 1.2.0

- **Acquisition:** ADC1+ADC2 regular simultaneous mode on `CH0=A0/PA3` and
  `CH1=A1/PC0`, TIM2 TRGO hardware trigger, circular DMA, 64-block drop-newest
  ring; selectable **100 / 200 / 500 kSPS and 1 MSPS** per channel at 216 MHz
  SYSCLK (15-cycle sampling ≤500 kSPS, 3-cycle sampling at 1 MSPS).
- **Raw stream (boot default):** protocol v7, 256-frame paired blocks, 32-byte
  header + 1024-byte payload, CRC-16/CCITT-FALSE, 1056-byte UDP datagram.
- **On-board spectrum analyzer (`FORMAT SPECTRUM`):**
  - 1024/2048/4096-point real FFT (default 4096), Hann / Blackman-Harris /
    flat-top windows (default Hann), DC removal, exponential linear-amplitude
    averaging 1–64 (default 4), target 1–50 fps (default 15).
  - Incremental per-loop state machine keeps the acquisition ring draining at
    1 MSPS (verified 0 board drops with 4096-point FFT).
  - Calibrated dBFS magnitudes encoded as uint16 `(dBFS + 120) * 256` clamped
    0–65535, relative to a 2048-count sine.
- **Spectrum stream:** protocol v8 chunks (up to 256 bins/channel, 16-byte
  spectrum header + planar CH0/CH1 magnitudes, ≤1072-byte datagram; 9 chunks for
  4096-point/2049-bin frames).
- **Control plane (UDP 5000 + serial USART3):** `START`, `STOP`, `STATUS`,
  `HELLO`/`INFO`, `RATE`, `FORMAT`, `FFT`, `WINDOW`, `AVG`, `FPS`, `SIG`.
  Analyzer configuration is refused while streaming (`ERR ... BUSY`).
  `HELLO` reports `proto=7` in raw mode and `proto=8` in spectrum mode with
  analysis fields and `raw=1 spectrum=1`.
- **PA4 test generator:** DAC1_OUT1, 1 Hz–31.25 kHz, sine/triangle/ramp/square/
  saw/DC, off by default.

## Host tools and desktop GUI

- **Core (`host/stm32daq`):** standard-library protocol parser/builder for
  versions 1–8, standard-library `SpectrumClient` with v8 chunk reassembly and
  counters, and `spectrum_math` dBFS/peak/THD helpers.
- **Windows 11 PySide6 GUI (`daq spectrum` or
  `python -m stm32daq.gui.spectrum_app`):**
  - connect/configure/start/stop with data-port PID lock
  - dual-channel overlay, CH0/CH1 visibility, dBFS/dBc scale
  - linear/log frequency axis, span presets and zoom
  - peak frequency/level and THD readouts, cursor frequency/level readout
  - scrolling CH0/CH1 waterfall
  - sample rate, FFT size, window, averaging and fps controls with apply/restart
- **Raw bench tools:** `tools/udp_receiver.py` and `tools/spectrum_check.py`
  validate v7 raw streams; if the board is left in `FORMAT SPECTRUM`, they
  automatically issue `STOP` + `FORMAT RAW` and re-query `HELLO`.

## Bench verification (NUCLEO-F746ZG, PA4 common tone to A0/A1)

| Test | Result |
|---|---|
| Build | RAM 213,712 B (65.22%), FLASH 79,648 B (7.60%); flashed via SWD |
| 100 kSPS, 4096 Hann avg 1, 5 kHz | bin 205 / 4999.66 Hz, −1.07 dBFS vs −1.12 expected, CH0=CH1 |
| 100 kSPS, 4096 Hann avg 1, 31.25 kHz | 31250.00 Hz, −1.14 dBFS, CH0=CH1 |
| 1 MSPS, 4096 Hann avg 1, 31.25 kHz | 31250.00 Hz, −1.13 dBFS, 0 drops/invalid/lost |
| 1 MSPS, 1024 flat-top avg 4 | 31250.00 Hz, −1.13 dBFS, 0 drops |
| 100 kSPS, 4096 Blackman-Harris avg 8 | 31250.00 Hz, −1.17 dBFS, 0 drops |
| Update rate | 12.11 fps (100 kSPS/4096), 14.31 fps (1 MSPS/4096), 12.23 fps (100 kSPS/2048) |
| Raw v7 regression | 391 pps, 100.07 kSPS/ch, 0 invalid, correlation 1.0000, skew +0.0003 µs, PASS |
| GUI offscreen live smoke | rc 0, no traceback, lock released, stream stopped, 0 drops |
| Serial CLI | format/fft/window/avg/fps report/set/invalid rejection and STATUS verified |
| Host tests | 253 passed |

## Build and flash

```bat
fetch-deps.cmd
build.cmd
flash.cmd
monitor.cmd -Port COM6 -Seconds 10
```

Default board IP is `192.168.1.60`; override with `build.cmd -BoardIp <ip>`.
Host setup:

```powershell
$env:PYTHONPATH = Join-Path $PWD 'host'
python -m pip install -e "host[gui,test]"
python -m pytest host\tests -q
python -m stm32daq.gui.spectrum_app --board 192.168.1.60 --data-port 5002
```

## Known limitations / next milestone

- The NUCLEO analog inputs are still unbuffered, unipolar 0–3.3 V without
  anti-alias filtering or protection. The M5 analog front end is the next
  hardware milestone.
- Host packaging retains the inherited portable tool names/window for now; the
  spectrum GUI is launched from source as above.
- Raspberry Pi host development is deferred; the current target is Windows 11.

## Documentation

- [README.md](README.md) — overview, quick start and verification highlights
- [docs/UDP_PROTOCOL.md](docs/UDP_PROTOCOL.md) — control plane, protocol v7 raw and v8 spectrum
- [docs/ADC_CONFIG.md](docs/ADC_CONFIG.md) — ADC/clock/DMA path and analyzer results
- [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) — build, test hooks and host tests
- [docs/SPECTRUM_PLAN.md](docs/SPECTRUM_PLAN.md) — architecture and milestones
- [docs/ROADMAP.md](docs/ROADMAP.md) — backlog and next steps
- [AGENTS.md](AGENTS.md) — firmware and host development rules
