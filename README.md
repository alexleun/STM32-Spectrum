# STM32-Spectrum

Bare-metal **dual-channel simultaneous-sampling spectrum analyzer firmware** for
the **NUCLEO-F746ZG** (STM32F746ZGT6, Cortex-M7), with Ethernet/UDP streaming,
**on-board FFT spectrum analysis** (protocol v8), PA4 test-signal generator,
serial status/CLI, and a **PySide6 desktop spectrum GUI** for Windows 11 hosts.

![MCU](https://img.shields.io/badge/MCU-STM32F746ZG-03234B)
![Transport](https://img.shields.io/badge/transport-UDP-1f6feb)
![Build](https://img.shields.io/badge/build-CMake%20%2B%20Ninja-064f8c)
![RTOS](https://img.shields.io/badge/RTOS-bare--metal-2ea44f)

**Status:** spectrum-only fork. The inherited 17-channel DAQ path has been
removed; the board boots directly into the **dual-channel simultaneous spectrum
path** (ADC1+ADC2, TIM2 TRGO hardware trigger, circular DMA) with selectable
rates **100 / 200 / 500 kSPS and 1 MSPS per channel** at 216 MHz SYSCLK and an
on-board windowed FFT analyzer. Raw protocol v7 stays the boot default and
remains selectable with `FORMAT RAW`; `FORMAT SPECTRUM` switches to chunked
protocol v8 spectrum frames consumed by the desktop GUI.

---

## What it does

- Samples **two channels simultaneously** on every trigger:
  - **CH0 = A0 / PA3** (ADC1_IN3, ADC2_IN3)
  - **CH1 = A1 / PC0** (ADC1_IN10, ADC2_IN10)
- Uses **ADC1 + ADC2 regular simultaneous mode** at selectable **100 / 200 /
  500 kSPS or 1 MSPS per channel** (up to 500 kHz Nyquist at 1 MSPS), 12-bit
  right-aligned, with 216 MHz SYSCLK (72 MHz APB1, 108 MHz APB2, 27 MHz ADC
  clock via PCLK2/4).
- Uses the **TIM2 TRGO update hardware trigger** with no TIM2 interrupt and
  circular 32-bit DMA on `ADC->CDR`.
- Publishes **256-frame paired blocks** through a 64-block drop-newest SPSC
  ring with drop and DMA-error accounting.
- Streams **protocol v7 raw** by default: 32-byte header + 1024-byte interleaved
  `(CH0, CH1)` payload, CRC-16/CCITT-FALSE, **1056-byte datagram** (~391 to
  ~3906 pps).
- **On-board spectrum analyzer** (`FORMAT SPECTRUM`): 1024/2048/4096-point real
  FFT (default 4096), Hann / Blackman-Harris / flat-top windows, DC removal,
  exponential linear-amplitude averaging 1-64 (default 4), target 1-50 fps
  (default 15), dBFS encoding `(dBFS + 120) * 256` clamped to `uint16`.
- Streams **protocol v8 spectrum chunks**: 32-byte header + 16-byte metadata
  (`bin_start`, `bin_count`, `total_bins`, `fft_size`, `window`, `avg`,
  `frame_seq`) + planar CH0/CH1 `uint16` magnitudes, up to 256 bins/chunk
  (1040-byte payload, 1072-byte datagram; 9 chunks for 4096-point FFT).
- Provides **HELLO/STATUS/RATE/FORMAT/FFT/WINDOW/AVG/FPS/START/STOP/SIG** on UDP
  5000 and matching serial console commands on USART3, plus a PA4 test generator
  (`SIG`, up to 31.25 kHz).
- **Windows 11 PySide6 desktop GUI** (`daq spectrum`): dual-channel spectrum
  overlay, dBFS/dBc, linear/log frequency, span, peak/THD and cursor readouts,
  CH0/CH1 waterfall history, and analyzer/sample-rate controls.
- Default board IP **`192.168.1.60`** so it can coexist with an STM32-DAQ board
  at `192.168.1.50`; override at build time with `build.cmd -BoardIp <ip>`.

---

## Quick start

```bat
fetch-deps.cmd
build.cmd
flash.cmd
monitor.cmd -Port COM6 -Seconds 10
```

Expected boot output:

```text
============================================================
 STM32-Spectrum  NUCLEO-F746ZG  STM32F746ZGTx
 Clock 216 MHz | UART 115200 | IP 192.168.1.60
 ACQ 100000 Hz x 2 ch (CH0=A0/PA3, CH1=A1/PC0) | UDP 5000/5001
 Paired blocks 256 frames | raw=v7 (1056 B) spectrum=v8 | PA4 tone on SIG
...
[    2.019] SPEC  100000Hz blk=781 drop=0 err=0 | NET up stream=off tx=0 skip=0 | CH0=1020 CH1=1008 phy=100F | sig=off
```

Capture the stream (default board `.60`; use `--data-port 5002` if local port
5001 is occupied):

```powershell
python tools\udp_receiver.py --data-port 5002 --seconds 10
```

Common-tone simultaneous-sampling proof (wire PA4 to both A0 and A1):

```powershell
python tools\spectrum_check.py --data-port 5002 --seconds 5
```

Expected: `~391 pps`, `~100 kSPS/ch`, `invalid 0`, correlation near `1.0000`,
skew near `0 µs`, **PASS**.

Open the desktop spectrum GUI (Windows 11, PySide6/pyqtgraph; install with
`python -m pip install -e "host[gui]"`):

```powershell
$env:PYTHONPATH = Join-Path $PWD 'host'
python -m stm32daq.gui.spectrum_app --board 192.168.1.60 --data-port 5002
# or, after installing the host package: daq spectrum --data-port 5002
```

The GUI takes the data-port PID lock, sends `FORMAT SPECTRUM` plus the selected
FFT/window/averaging/fps/rate, and displays CH0/CH1 spectrum frames. Existing
raw tools require `FORMAT RAW` (the boot default); the GUI leaves the board in
`SPECTRUM` format until changed.

---

## Hardware

| Item | Value |
|---|---|
| Board | NUCLEO-F746ZG (STM32F746ZGT6, LQFP144) |
| Debug probe | on-board ST-LINK/V2-1 |
| VCP / console | USART3 115200 8N1 (COM6 on the current board) |
| Ethernet PHY | LAN8742A, RMII, address 0 |
| Spectrum inputs | CH0 = PA3/A0, CH1 = PC0/A1 (both ADC1+ADC2) |
| Test signal | PA4 = DAC1_OUT1 (`SIG` table/DMA generator, off by default) |
| Trigger | TIM2 TRGO update, 100 kHz, no update ISR |
| DMA | DMA2 Stream 0 / Channel 0, circular 32-bit words from `ADC->CDR` |
| LEDs | LD1 PB0, LD2 PB7, LD3 PB14 (active high) |
| User button | B1 PC13, active-high (no internal pull; external pull-down) |
| Board IP | `192.168.1.60` default, per-board via `-BoardIp` |
| Host IP | `192.168.1.106/24` static (wired NIC) |
| UDP | control `5000`, data `5001` (or `START <port>`) |

See [docs/PINOUT.md](docs/PINOUT.md) and
[docs/ADC_CONFIG.md](docs/ADC_CONFIG.md).

---

## Wire protocol

Control (UDP 5000):

```text
START [<port>] -> stream to sender on port 5001 or <port> (1024-65535)
STOP           -> stop streaming
STATUS         -> link/stream/tx/skip/channels/rate/tick/fault/drop + format/fft/window/avg/fps/bins
HELLO/INFO     -> firmware, proto (7 raw / 8 spectrum), ch=2, frames=256, rate, board IP, CH0/CH1, analysis config
RATE <hz>      -> 100000 | 200000 | 500000 | 1000000 (refused while streaming)
FORMAT [raw|spectrum]      -> select v7 raw or v8 on-board FFT stream (default raw; refused while streaming)
FFT <1024|2048|4096>       -> analyzer FFT size (default 4096; refused while streaming)
WINDOW <hann|blackmanharris|flattop>  -> analyzer window (default hann; refused while streaming)
AVG <1..64>                -> exponential averaging (default 4; refused while streaming)
FPS <1..50>                -> target spectrum updates/s (default 15; refused while streaming)
SIG <args>     -> PA4 test waveform: on/off/wave/freq/amp/offset/reset/status
```

Data (UDP 5001 by default) uses one of two formats:

- **v7 raw (default):** one 1056-byte datagram per 256-frame block:

| Offset | Size | Field |
|---:|---:|---|
| 0 | 4 | magic `DAQ1` |
| 4 | 1 | version `7` |
| 5 | 1 | header length `32` |
| 6 | 2 | flags (bit 0 streaming, bit 1 tick valid) |
| 8 | 4 | sequence |
| 12 | 4 | timestamp (ms) |
| 16 | 4 | sample rate (`100000`/`200000`/`500000`/`1000000`) |
| 20 | 2 | channels (`2`) |
| 22 | 2 | frames (`256`) |
| 24 | 2 | payload bytes (`1024`) |
| 26 | 2 | CRC-16/CCITT-FALSE over payload |
| 28 | 4 | `sync_tick` (last frame index of the block) |
| 32 | 1024 | 256 × little-endian `(CH0 u16, CH1 u16)` pairs |

- **v8 spectrum:** chunked frames, up to 1072 bytes per datagram. Header is the
  same 32-byte layout with version `8`, `frames=total_bins`; the payload starts
  with 16-byte little-endian metadata `bin_start, bin_count, total_bins,
  fft_size, window, avg` (`u16`) and `frame_seq` (`u32`), followed by `bin_count`
  CH0 `uint16` magnitudes and then `bin_count` CH1 magnitudes. Magnitudes are
  `(dBFS + 120) * 256`, relative to a 2048-count sine. See
  [docs/UDP_PROTOCOL.md](docs/UDP_PROTOCOL.md) for the full field table.

Full details: [docs/UDP_PROTOCOL.md](docs/UDP_PROTOCOL.md).

---

## Serial console and LEDs

```text
help
status
stream start [ip] [port]
stream stop
ui compact|dashboard
rate [<hz>]                  report or set spectrum rate (100000/200000/500000/1000000)
format [raw|spectrum]        report or set data format (v7 raw / v8 spectrum)
fft [1024|2048|4096]         report or set on-board FFT size
window [hann|blackmanharris|flattop]  report or set FFT window
avg [1-64]                   report or set exponential averaging
fps [1-50]                   report or set target spectrum update rate
reset
sig [args]                   PA4 signal generator: status,on,off,wave,freq,amp,offset,reset
debug fault                  inject acquisition fault (reset to recover)
debug stall <ms>             pause drain (ring overflow test)
debug txskip <ms>            simulate TX backpressure
debug linkdown / linkup      simulate link-down for START refusal
debug sig on|off             PA4 122.07 Hz triangle skew preset
```

B1 short press toggles compact/dashboard; long press (2 s) prints help.

| LED | Meaning |
|---|---|
| LD1 | 1 Hz heartbeat |
| LD2 | ~2 Hz while acquisition runs |
| LD3 | off = link down, 1 Hz = link up, solid = streaming |
| all | ~5 Hz fault pattern |

---

## Verification highlights (bench, NUCLEO-F746ZG)

| Test | Result |
|---|---|
| 100 kSPS stream (2 s) | 391.3 pps, 100.17 kSPS/ch, 0 invalid, 0 drops |
| 200 kSPS stream (2 s) | 781.7 pps, 200.12 kSPS/ch, 0 invalid, 0 drops |
| 500 kSPS stream (2 s) | 1954.0 pps, 500.23 kSPS/ch, 0 invalid, 0 drops |
| 1 MSPS stream (3 s) | 3907.1 pps, 1000.22 kSPS/ch, 0 invalid, 0 drops |
| Integrity | 0 invalid, 0 sequence loss, 0 board drops; CRC valid (RAM table) |
| Common PA4 tone at 31.25 kHz (A0+A1) | skew ±0.0004 µs across 100/200/500/1000 kSPS, correlation 1.0000, PASS |
| Ring overflow (`debug stall 1000`) | `acq_drop=360`, acquisition continued |
| Fault (`debug fault`) | fault reported, LEDs pattern, publishes stopped |
| Network | board at `192.168.1.60`, ping/HELLO/capture OK |
| M4 on-board FFT, 100 kSPS, 5 kHz PA4 (4096 Hann, avg 1) | peak bin 205 / 4999.7 Hz, −1.07 dBFS (expected −1.12), CH0=CH1, 0 drops/invalid/lost |
| M4 on-board FFT, 100 kSPS, 31.25 kHz PA4 (4096 Hann/BH) | 31250.00 Hz, −1.14 dBFS Hann / −1.17 dBFS Blackman-Harris avg 8, CH0=CH1, 0 drops |
| M4 on-board FFT, 1 MSPS, 31.25 kHz PA4 (4096 Hann, 1024 flat-top) | 31250.00 Hz, −1.13 dBFS both, 0 board drops, 0 invalid/lost/dropped frames |
| M4 update rate | 12.11 fps at 100 kSPS, 14.31 fps at 1 MSPS (4096 Hann, target 15), 12.23 fps at 100 kSPS with 2048 FFT; 0 drops |
| M4 serial CLI | `format/fft/window/avg/fps` status/report/set + invalid rejection verified on COM6 |
| M4 GUI live smoke (offscreen PySide6) | connect/config/stream/close OK, lock released, board returns stream=off, 0 drops |
| Raw v7 regression after M4 flash | 391 pps, 100.07 kSPS/ch, 0 invalid, correlation 1.0000, skew +0.0003 µs, PASS |
| Host tests | `python -m pytest host\tests` (253 tests, using this fork's `host/`) |

---

## Repository layout

```text
App/                      spectrum firmware application
  spectrum.c/h            ADC1+ADC2 dual simultaneous acquisition, ring, stats
  spectrum_analysis.c/h   on-board windowed FFT, averaging, dBFS encoding
  app.c/h                 orchestration, boot start, drain/analyzer feed loop
  net_udp.c/h             UDP control plane + v7 raw / v8 spectrum stream
  ui.c/h                  LEDs, serial dashboard, CLI
  sig_gen.c/h             PA4 DAC test generator
Core/, LWIP/              CubeMX-generated clock/startup/USART/LwIP/Ethernet glue
DAQBoard.ioc              CubeMX hardware source (clock, pins, DAC/TIM6, LwIP)
Drivers/, Middlewares/    local copies from fetch-deps (git-ignored)
tools/                    udp_receiver.py, spectrum_check.py
host/                     Python host core/CLI/GUI framework + tests
  stm32daq/gui/spectrum_window.py, spectrum_app.py  PySide6 spectrum desktop GUI
  stm32daq/spectrum_client.py, spectrum_math.py     v8 client/reassembly/math
openspec/                 spectrum specs and change history
docs/                     spectrum docs (host docs under docs/host/)
```

## Documentation

- [docs/SPECTRUM_PLAN.md](docs/SPECTRUM_PLAN.md) - architecture, ADC limits and milestones
- [docs/ROADMAP.md](docs/ROADMAP.md) - task order and current status
- [docs/ADC_CONFIG.md](docs/ADC_CONFIG.md) - spectrum ADC/TIM2/DMA configuration and bench evidence
- [docs/UDP_PROTOCOL.md](docs/UDP_PROTOCOL.md) - control plane and protocol v7 raw / v8 spectrum
- [docs/PINOUT.md](docs/PINOUT.md) - board pin map
- [docs/BOARDS.md](docs/BOARDS.md) - bench board address and coexisting STM32-DAQ board
- [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) - workflow and test hooks

The Python host framework (`host/`) is retained as the foundation for the
upcoming spectrum UI; its tests remain under `host/tests/`.

## Milestones

1. **M3:** higher spectrum rate presets (200/500 kSPS, stretch 1 MSPS), block/ring/LwIP optimization and benchmarking — done.
2. **M4:** on-board FFT spectrum engine, compact protocol v8 and Windows 11 PySide6 desktop GUI — in progress/bench verification.
3. **M5:** analog front end (AC coupling/bias, low-impedance driver, anti-alias filter, protection, calibration).

## License

Original code is released under the MIT License; see [LICENSE](LICENSE).
ST HAL/CMSIS/LwIP/LAN8742 sources are not redistributed; see
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
