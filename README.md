# STM32-Spectrum

Bare-metal **dual-channel simultaneous-sampling spectrum analyzer** for the
**NUCLEO-F746ZG** (STM32F746ZGT6, Cortex-M7), with on-board FFT analysis,
Ethernet/UDP streaming, a PA4 test-tone generator, a serial console/CLI, and a
**PySide6 desktop GUI** for Windows 11.

[![Host CI](https://github.com/alexleun/STM32-Spectrum/actions/workflows/host.yml/badge.svg)](https://github.com/alexleun/STM32-Spectrum/actions/workflows/host.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
![MCU](https://img.shields.io/badge/MCU-STM32F746ZG-03234B)
![Transport](https://img.shields.io/badge/transport-UDP-1f6feb)
![Build](https://img.shields.io/badge/build-CMake%20%2B%20Ninja-064f8c)
![RTOS](https://img.shields.io/badge/RTOS-bare--metal-2ea44f)

STM32-Spectrum is a spectrum-only fork of **STM32-DAQ**. The inherited
17-channel DAQ path has been removed; the firmware boots directly into the
dual-channel acquisition and analysis path. Board IP default is
`192.168.1.60`, so it can coexist with an STM32-DAQ board at `192.168.1.50`.

Portable Windows host packages and source snapshots are published on the
[GitHub Releases](https://github.com/alexleun/STM32-Spectrum/releases) page.

## Screenshot

![STM32-Spectrum Windows spectrum GUI](docs/images/spectrum_gui.png)

*Windows 11 PySide6 GUI showing live NUCLEO-F746ZG data at 100 kSPS: dual
CH0/CH1 spectrum with a 5 kHz PA4 test tone and marker, waterfall history,
CH1-CH0 phase plot, marker table, readouts and the dockable Setup & Display
panel.*

## Current status

**M4 is complete and bench-verified** on the NUCLEO-F746ZG; the first public
release ships **firmware 1.3.0** and **host 0.3.0**:

- Dual-channel ADC1+ADC2 simultaneous acquisition at **100 / 200 / 500 kSPS
  and 1 MSPS per channel** (216 MHz SYSCLK, 27 MHz ADC clock).
- **Raw protocol v7** is the boot default (time-domain `(CH0, CH1)` pairs).
- **On-board FFT analyzer** produces **protocol v9** spectrum frames
  (`FORMAT SPECTRUM`) with 1024/2048/4096-point FFT, selectable window,
  averaging and update rate, magnitudes and CH1-CH0 phase difference.
- **Windows 11 PySide6 GUI** displays dual-channel spectra, waterfall, peak/THD
  and cursor/phase readouts, controls the analyzer, and exports CSV/PNG.
- Raw bench tools auto-switch a spectrum-mode board back to `FORMAT RAW`.

## Key features

### Acquisition

- Two simultaneous channels:
  - **CH0 = A0 / PA3** (ADC1_IN3, ADC2_IN3; master)
  - **CH1 = A1 / PC0** (ADC1_IN10, ADC2_IN10; slave)
- **ADC1 + ADC2 regular simultaneous** mode, 12-bit right-aligned, 1 rank.
- **TIM2 TRGO update** hardware trigger, no TIM2 interrupt.
- **DMA2 Stream 0 / Channel 0** circular, 32-bit words from `ADC->CDR`,
  double half-buffer `2 × 256` words.
- **256-frame paired blocks** through a 64-block drop-newest SPSC ring with
  drop/DMA-error accounting.
- Rates and sample times:

| Rate per channel | ADC sample time | Conversion time | Trigger period |
|---:|---:|---:|---:|
| 100 kSPS | 15 cycles | 1.0 µs | 10 µs |
| 200 kSPS | 15 cycles | 1.0 µs | 5 µs |
| 500 kSPS | 15 cycles | 1.0 µs | 2 µs |
| 1 MSPS | 3 cycles | 0.556 µs | 1 µs |

The 1 MSPS mode requires a low-impedance source (the PA4 test generator works
on the bench).

### On-board spectrum analyzer (`FORMAT SPECTRUM`)

- FFT sizes: **1024 / 2048 / 4096** (default 4096).
- Windows: **Hann** (default), **Blackman-Harris**, **flat-top**.
- DC mean removed per channel before windowing.
- Exponential linear-amplitude averaging **1–64** (default 4).
- Target update rate **1–50 fps** (default 15), using window decimation.
- Magnitude normalized by window coherent gain, relative to a 2048-count
  full-scale sine; encoded as uint16 `(dBFS + 120) * 256`, clamped 0–65535
  (`-120 dBFS` floor).
- CH1-CH0 phase difference per bin computed from the complex FFTs and encoded
  as int16 centidegrees (-18000..18000) in protocol v9.
- Incremental analyzer state machine advances one bounded slice per main-loop
  pass so the 1 MSPS ring keeps draining (verified **0 board drops** with
  4096-point FFT).

Analyzer configuration is accepted only while idle (`ERR ... BUSY` otherwise).
The analyzer settings are independent of `FORMAT`; `HELLO` reports `proto=7` in
raw mode and `proto=9` in spectrum mode (host also accepts v8 magnitude frames).

### Network streams (UDP)

- Raw protocol v7: 32-byte header + 1024-byte payload (256 frame-major
  `(CH0 u16, CH1 u16)` pairs), CRC-16/CCITT-FALSE, **1056-byte datagram**.
- Spectrum protocol v9: 32-byte header + 16-byte spectrum metadata
  (`bin_start`, `bin_count`, `total_bins`, `fft_size`, `window`, `avg`,
  `frame_seq`) + planar CH0/CH1 uint16 magnitudes + planar CH1-CH0 int16 phase;
  up to 192 bins/channel per chunk, **≤1200-byte datagram**; 11 chunks for a
  4096-point/2049-bin frame. Protocol v8 magnitude-only chunks are still
  accepted by the host.
- Control plane on **UDP 5000** (ASCII commands/replies).
- Data plane on **UDP 5001** by default; `START <port>` selects another port.
- Full format details: [docs/UDP_PROTOCOL.md](docs/UDP_PROTOCOL.md).

### Host tools and Windows GUI

- **`host/stm32spectrum` core (standard library only):** protocol v7 raw / v8+v9
  spectrum parsing and builders, `SpectrumClient` with v8/v9 chunk reassembly
  and counters, dBFS/peak/THD helpers, PID lock and a spectrum-only CLI.
- **PySide6 desktop spectrum GUI** (`stm32-spectrum spectrum` or
  `python -m stm32spectrum.gui.spectrum_app`):
  - connection controls and data-port PID lock
  - dual-channel CH0/CH1 overlay with visibility checkboxes
  - compact right-side dockable Setup & Display panel, standard File/Setup/View/Help menus, and top toolbar (Connect/Start, Stop, Default, Auto)
  - Default and Auto buttons (restore defaults; auto-fit vertical scale/full span)
  - dBFS / dBc scale, log/linear frequency axis, custom Frequency Start/Stop (kHz) + Full span; optional legend toggle (hidden by default)
  - crosshair Cursor toggle with frequency/dB/phase readout
  - Spectrum / Waterfall / Marker table view visibility toggles
  - peak frequency/level, THD, cursor and CH1-CH0 phase readouts
  - optional CH1-CH0 difference and CH1/CH0 ratio magnitude traces
  - up to 8 numbered frequency/dB markers with M1-relative deltas; Peak Marker cycles next-highest distinct peaks and click-to-add places markers manually
  - per-channel Max Hold, Min Hold and linear-power Average traces (rolling frame window) with Clear
  - CH0/CH1 waterfall history (frequency X, history/time Y) and phase plot (v9 frames)
  - rate, FFT size, window, averaging and fps controls with stop/apply/restart
  - Export CSV (current frame + markers/traces metadata) and Save PNG screenshot
- **Raw bench tools:** `tools/udp_receiver.py` and `tools/spectrum_check.py`.
  If the board is left in `FORMAT SPECTRUM`, both tools issue `STOP` +
  `FORMAT RAW` before capturing.

## Quick start

Prerequisites: Windows with STM32CubeIDE/toolchain installed, ST-LINK probe,
and Python 3.11+ for host tools/tests.

### 1. Build, flash and monitor firmware

```bat
fetch-deps.cmd          :: once: copy ST HAL/CMSIS/LwIP into Drivers/Middlewares
build.cmd               :: Debug build -> build\Debug\STM32_Spectrum.elf/.bin/.hex
flash.cmd               :: SWD flash + reset
monitor.cmd -Port COM6 -Seconds 10
```

Override the board IP at build time with `build.cmd -BoardIp <ip>` (CMake caches
`DAQ_BOARD_IP`; pass `-BoardIp` explicitly when changing it).

Expected boot banner/status:

```text
 STM32-Spectrum  NUCLEO-F746ZG  STM32F746ZGTx
 Clock 216 MHz | UART 115200 | IP 192.168.1.60
 ACQ 100000 Hz x 2 ch (CH0=A0/PA3, CH1=A1/PC0) | UDP 5000/5001
 Paired blocks 256 frames | raw=v7 (1056 B) spectrum=v9 | PA4 tone on SIG
[    2.019] SPEC  100000Hz blk=781 drop=0 err=0 | NET up stream=off tx=0 skip=0 | ...
```

### 2. Raw v7 capture and common-tone check

Use `--data-port 5002` if local UDP port 5001 is already occupied:

```powershell
$env:PYTHONPATH = Join-Path $PWD 'host'
python tools\udp_receiver.py --data-port 5002 --seconds 10
python tools\spectrum_check.py --data-port 5002 --seconds 5
```

`spectrum_check.py` needs PA4 wired to both A0/A1 (or `--no-setup` for an
external common tone) and expects ~391 pps at 100 kSPS/ch, 0 invalid, high
correlation, skew near 0 µs.

### 3. Spectrum desktop GUI

Use a prebuilt package from
[GitHub Releases](https://github.com/alexleun/STM32-Spectrum/releases) (extract
`STM32-Spectrum-0.3.0-win64.zip`, run `STM32-Spectrum.exe`; `stm32-spectrum-cli.exe`
is included), or install from source. Install the Qt extra once:

```powershell
python -m pip install -e "host[gui,test]"
```

Launch the GUI (from the repo root with `PYTHONPATH=host` if not installed):

```powershell
$env:PYTHONPATH = Join-Path $PWD 'host'
python -m stm32spectrum.gui.spectrum_app --board 192.168.1.60 --data-port 5002
# or, after installing the host package:
stm32-spectrum spectrum --board 192.168.1.60 --data-port 5002
```

The GUI takes the data-port PID lock, configures `FORMAT SPECTRUM` with the
selected rate/FFT/window/averaging/fps, starts streaming and stops on close.
It leaves the board in `FORMAT SPECTRUM`; run the raw tools above to switch
back to raw v7 automatically.

### 4. Host tests

```powershell
$env:PYTHONPATH = Join-Path $PWD 'host'
python -m pytest host\tests -q
```

The suite includes protocol v7/v8/v9, fixtures/reassembly/client, CLI, peak/THD
math, PID lock, export/phase math and offscreen PySide6 GUI tests.

## Hardware

| Item | Value |
|---|---|
| Board | NUCLEO-F746ZG (STM32F746ZGT6, LQFP144) |
| Debug probe | on-board ST-LINK/V2-1, SWD |
| VCP / console | USART3 115200 8N1 (COM6 on current bench board) |
| Clock | HSE 8 MHz bypass → SYSCLK 216 MHz; APB1 54 MHz (TIM2 108 MHz), APB2 108 MHz; ADC 27 MHz (PCLK2/4) |
| Spectrum inputs | CH0 = PA3/A0, CH1 = PC0/A1 (ADC1+ADC2) |
| Trigger | TIM2 TRGO update; no update ISR |
| DMA | DMA2 Stream 0 / Channel 0, circular 32-bit words from `ADC->CDR` |
| Test signal | PA4 = DAC1_OUT1 (`SIG` generator, 1 Hz–31.25 kHz, off by default) |
| Ethernet | RMII, LAN8742A PHY address 0 |
| LEDs | LD1 PB0, LD2 PB7, LD3 PB14 (active high) |
| User button | B1 PC13, active-high; external pull-down, no internal pull |
| Board IP | `192.168.1.60/24` default; override via `-BoardIp` |
| Host IP | `192.168.1.106/24` static wired NIC on the bench |
| UDP ports | control `5000`, data `5001` default (`START <port>` selects another) |

Pin map: [docs/PINOUT.md](docs/PINOUT.md).
ADC/DMA/clock details: [docs/ADC_CONFIG.md](docs/ADC_CONFIG.md).

## Control commands

UDP port 5000 accepts ASCII commands terminated by `\n` or `\r\n`; the serial
console accepts the same analyzer/stream commands. Replies go to the sender.

| Command | Purpose |
|---|---|
| `START [<port>]` / `STOP` | Start streaming to sender or stop |
| `STATUS` | Link, stream, TX/skip/drop counters, rate, fault, analyzer config |
| `HELLO` / `INFO` | Identity + 2 channel descriptor lines + `CHEND`; `proto=7` raw / `proto=9` spectrum (v8 accepted by host) |
| `RATE <hz>` | `100000`, `200000`, `500000`, `1000000` (idle only) |
| `FORMAT [raw\|spectrum]` | Select v7 raw (default) or v9 on-board FFT (idle only) |
| `FFT <1024\|2048\|4096>` | On-board FFT size (idle only) |
| `WINDOW <hann\|blackmanharris\|flattop>` | FFT window (idle only) |
| `AVG <1..64>` | Exponential linear-amplitude averaging (idle only) |
| `FPS <1..50>` | Target spectrum updates/s (idle only) |
| `SIG <args>` | PA4 generator: `status`, `on`, `off`, `wave`, `freq`, `amp`, `offset`, `reset` |

Serial console also has `stream start [ip] [port]`, `stream stop`, `ui
compact|dashboard`, `reset`, and debug hooks (`debug fault`, `debug stall`,
`debug txskip`, `debug linkdown|linkup`, `debug sig on|off`). See
[docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) for details.

### LEDs and button

| LED / button | Meaning |
|---|---|
| LD1 | 1 Hz heartbeat |
| LD2 | ~2 Hz while acquisition runs |
| LD3 | off = link down, 1 Hz = link up, solid = streaming |
| all LEDs | ~5 Hz fault pattern |
| B1 short press / long press | Toggle compact/dashboard / print help (2 s) |

## Verification highlights

Bench results on NUCLEO-F746ZG, 2026-12-22 (firmware 1.3.0):

| Test | Result |
|---|---|
| Build (firmware 1.3.0) | RAM 234,336 B (71.51%), FLASH 80,656 B (7.69%); flashed via SWD |
| Raw v7 rates (100/200/500 kSPS, 1 MSPS) | ~391/782/1954/3908 pps, 0 invalid, 0 drops |
| Common PA4 31.25 kHz tone | correlation 1.0000, skew +0.0003 µs, PASS |
| On-board FFT, 100 kSPS, 5 kHz amp 1800 | bin 205 / 4999.66 Hz, −1.07 dBFS vs −1.12 expected, CH0=CH1 |
| On-board FFT, 100 kSPS, 31.25 kHz | 31250.00 Hz, −1.14 dBFS Hann / −1.17 dBFS Blackman-Harris avg 8 |
| On-board FFT, 1 MSPS, 31.25 kHz | 31250.00 Hz, −1.12 dBFS; 4096 Hann; 0 board drops |
| Protocol v9 phase, common PA4 tone | CH1-CH0 phase 0.0° at 100 kSPS and 1 MSPS, 2049 phase bins, 0 drops/invalid/lost |
| GUI export / phase | CSV/PNG export, CH1-CH0/ratio traces, 90° synthetic phase plot/cursor tests |
| GUI markers/traces | 8 markers with calibrated parabolic dB/delta, max/min hold, linear-power average, CSV columns/tests |
| Update rate | 12.11 fps (100 kSPS/4096), 14.31 fps (1 MSPS/4096), 12.23 fps (100 kSPS/2048) |
| Raw v7 regression | 391 pps, 100.07 kSPS/ch, 0 invalid/lost, skew +0.0003 µs, PASS |
| Serial CLI | `format/fft/window/avg/fps` report/set/invalid rejection + STATUS verified |
| GUI offscreen live smoke | connect/config/stream/close OK, lock released, stream stopped, 0 drops |
| Host tests | 56 passed |
| OpenSpec | 8 specs pass strict validation |

Remaining measurement limitation: the NUCLEO analog inputs are unbuffered,
unipolar 0–3.3 V, with no protection or anti-alias filter. The M5 analog front
end is the next hardware milestone.

## Repository layout

```text
App/Inc, App/Src/         firmware: spectrum.c/h (ADC+DMA+ring), spectrum_analysis.c/h
                          (FFT/window/averaging), app.c/h, net_udp.c/h, ui.c/h, sig_gen.c/h
Core/, LWIP/              CubeMX-generated clock/startup/USART/LwIP/Ethernet glue
DAQBoard.ioc              CubeMX hardware source (clock, pins, DAC/TIM6, LwIP)
Drivers/, Middlewares/    local copies from fetch-deps.cmd (git-ignored)
scripts/                  build/flash/monitor/debug/probe/cubemx/package helpers
tools/                    udp_receiver.py, spectrum_check.py (raw v7 bench tools)
host/                     Python host app core/CLI/GUI + tests
  stm32spectrum/protocol.py    v7 raw / v8+v9 spectrum packet/HELLO parsing and builders
  stm32spectrum/spectrum_client.py, spectrum_math.py  v8/v9 client/reassembly/math
  stm32spectrum/cli.py         spectrum-only CLI (spectrum/info/status/rate/sig/config)
  stm32spectrum/gui/spectrum_window.py, spectrum_app.py  PySide6 spectrum GUI
  packaging/              PyInstaller specs + portable Windows release builder
docs/                     protocol, ADC, pinout, boards, development, roadmap, plan
openspec/                 specs and archived change history
```

## Documentation

- [RELEASE_NOTES.md](RELEASE_NOTES.md) — M4 release notes and verification summary
- [CHANGELOG.md](CHANGELOG.md) — version history and release highlights
- [CONTRIBUTING.md](CONTRIBUTING.md) — bug reports, pull requests, build/test workflow
- [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) — community expectations and reporting
- [SECURITY.md](SECURITY.md) — supported versions and private vulnerability reporting
- [AGENTS.md](AGENTS.md) — firmware and host development rules for contributors/agents
- [docs/UDP_PROTOCOL.md](docs/UDP_PROTOCOL.md) — control plane, protocol v7 raw and v8/v9 spectrum
- [docs/ADC_CONFIG.md](docs/ADC_CONFIG.md) — ADC/clock/DMA path, analyzer settings and bench evidence
- [docs/AFE_M5.md](docs/AFE_M5.md) — M5 analog front-end requirements, breadboard topology/BOM and test plan
- [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) — build/test hooks and host workflow
- [docs/SPECTRUM_PLAN.md](docs/SPECTRUM_PLAN.md) — architecture, limits and milestones
- [docs/ROADMAP.md](docs/ROADMAP.md) — completed milestones and next backlog
- [docs/PINOUT.md](docs/PINOUT.md) — NUCLEO-F746ZG pin usage
- [docs/BOARDS.md](docs/BOARDS.md) — bench board addresses and LAN coexistence
- [host/README.md](host/README.md) — host package layout, CLI and spectrum GUI
- [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) — ST/Arm/LwIP licensing notes

## Milestones

- **M0–M2 — Fork, bring-up, dual-channel simultaneous capture:** done.
- **M3 — Higher rates:** done (100/200/500 kSPS and 1 MSPS, 216 MHz SYSCLK).
- **M4 — On-board spectrum engine + Windows 11 GUI:** done (FFT, protocol v9
  with phase, GUI export/phase, bench-verified).
- **M5 — Analog front end — next:** AC/DC coupling and bias, low-impedance
  buffer, anti-alias filter, input protection/attenuation, calibration and
  noise/THD/SFDR/ENOB measurements. See [docs/AFE_M5.md](docs/AFE_M5.md) for
  requirements, breadboard topology/BOM and test plan.

## CLI quick reference

```powershell
stm32-spectrum spectrum --board 192.168.1.60 --data-port 5002
stm32-spectrum info --board 192.168.1.60
stm32-spectrum status --board 192.168.1.60
stm32-spectrum config --fft 2048 --window blackmanharris --avg 8 --fps 10
stm32-spectrum rate --hz 1000000
stm32-spectrum sig on
```

`stm32-spectrum spectrum` is the only command that imports Qt; control commands use the
standard-library UDP client and do not open the data port.

Raspberry Pi host development is deferred; the current host target is Windows 11
with PySide6.

## Contributing and security

Contributions are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md) and the
[Code of Conduct](CODE_OF_CONDUCT.md). For security issues, follow
[SECURITY.md](SECURITY.md) and report privately rather than opening a public
issue.

## License

Original project code is released under the MIT License; see [LICENSE](LICENSE).
ST HAL/CMSIS/LwIP/LAN8742 sources are not redistributed; see
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
