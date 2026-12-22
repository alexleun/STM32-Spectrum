# AGENTS.md - STM32-Spectrum

> Spectrum-only fork of STM32-DAQ. Bare-metal dual-channel simultaneous-sampling
> spectrum analyzer firmware for NUCLEO-F746ZG (STM32F746ZGT6, Cortex-M7).
> The inherited 17-channel DAQ path has been removed; the firmware boots
> directly into the spectrum acquisition path.

## What this project is

- **Firmware target:** `STM32_Spectrum` (`build/Debug/STM32_Spectrum.elf/.bin/.hex`).
- **Acquisition:** ADC1+ADC2 regular simultaneous mode at selectable
  **100/200/500 kSPS and 1 MSPS per channel** (50-500 kHz Nyquist), 12-bit, on
  `CH0=A0/PA3 (IN3)` and `CH1=A1/PC0 (IN10)`. 15-cycle sample time for
  100/200/500 kSPS, 3-cycle sample time for 1 MSPS.
- **Trigger:** TIM2 update TRGO (`TIM_TRGO_UPDATE`) into ADC1
  (`ADC_EXTERNALTRIGCONV_T2_TRGO`, rising edge), **no TIM2 interrupting/update
  ISR**. ARR is computed from the 108 MHz TIM2 clock (`/rate - 1`).
- **DMA:** DMA2 Stream 0 / Channel 0, circular, 32-bit words from `ADC->CDR`
  (CH0 low half, CH1 high half), double half buffer `2 x 256` words.
- **Blocks:** 256 frames interleaved `(CH0, CH1)` u16 = 1024 B payload,
  64-block drop-newest SPSC ring (~16 ms margin at 1 MSPS).
- **Transport:** protocol v7 raw (boot default) = 32-byte header + 1024-byte
  payload, CRC-16 (RAM table), 1056-byte UDP datagram, ~391 to ~3906 packets/s
  depending on rate. Protocol v9 (`FORMAT SPECTRUM`) = chunked on-board FFT
  spectrum frames, 16-byte spectrum header + planar CH0/CH1 `uint16` dBFS
  magnitudes + planar CH1-CH0 int16 phase (0.01°), up to 192 bins/channel and
  1200-byte datagram; protocol v8 magnitude-only chunks remain accepted by
  the host for compatibility.
- **On-board analyzer:** `spectrum_analysis.c/h` computes 1024/2048/4096-point
  windowed real FFT (default 4096 Hann), removes DC, averages linear amplitude
  exponentially (1-64, default 4), emits at 1-50 fps (default 15) using window
  decimation, and encodes `(dBFS + 120) * 256` relative to a 2048-count sine.
  `FORMAT RAW|SPECTRUM`, `FFT`, `WINDOW`, `AVG`, `FPS` are idle-only and match
  the serial CLI; raw streaming stays selectable for bench tools.
- **PA4 test tone:** DAC1_OUT1 via `sig_gen` (table + TIM6 + DMA1 Stream 5), off
  by default; 1 Hz-31.25 kHz, used for common-tone simultaneous-sampling checks.
- **Host:** Python standard-library core/CLI (`spectrum_client.py`,
  `spectrum_math.py`, `spectrum_traces.py`, protocol v7/v8/v9) plus Windows 11 PySide6 desktop spectrum
  GUI under `host/stm32spectrum/gui/spectrum_window.py`/`spectrum_app.py`, launched
  with `stm32-spectrum spectrum` or `python -m stm32spectrum.gui.spectrum_app`.

## Hardware facts

| Item | Value |
|---|---|
| Board | NUCLEO-F746ZG, STM32F746ZGT6, LQFP144 |
| Debug probe | on-board ST-LINK/V2-1, VCP USART3 115200 (current board COM6) |
| HSE / SYSCLK | 8 MHz bypass / 216 MHz (voltage scale 1, overdrive, 7 WS, I-cache); APB1 54 MHz (timer 108 MHz), APB2 108 MHz |
| ADC clock | 27 MHz (PCLK2/4); 15-cycle sample = 27 cycles = 1.0 µs (used ≤500 kSPS); 3-cycle sample = 15 cycles = 0.556 µs (1 MSPS) |
| Spectrum inputs | CH0 = A0/PA3 (ADC1+ADC2 IN3), CH1 = A1/PC0 (ADC1+ADC2 IN10) |
| Test signal | PA4 = DAC1_OUT1, off by default (`SIG ...`) |
| LEDs | LD1 PB0, LD2 PB7, LD3 PB14, active high |
| User button | B1 PC13, active-high, external pull-down; **no internal pull** |
| Ethernet | RMII, LAN8742A PHY address 0 |
| Board IPv4 | `192.168.1.60/24` default for STM32-Spectrum (STM32-DAQ uses `.50`); override via `build.cmd -BoardIp` |
| Board MAC | UID-derived `02:xx:xx:xx:xx:xx`, unique per MCU |
| PC (test host) | `192.168.1.106/24` static (or another `.1.x` in `192.168.1.0/24`) |
| UDP | control `5000`, data `5001` default (`START <port>` selects another) |

## Commands

```bat
fetch-deps.cmd                 :: copy ST HAL/CMSIS/LwIP into Drivers/Middlewares (once)
build.cmd                      :: Debug build (STM32_Spectrum)
build.cmd -Clean               :: clean configure/build
build.cmd -BoardIp 192.168.1.60
flash.cmd                      :: SWD flash + reset
flash.cmd -BoardIp 192.168.1.60
monitor.cmd -Port COM6 -Seconds 10
debug.cmd -Batch               :: OpenOCD + GDB smoke
probe.cmd                      :: ST-LINK, COM ports, MBED drive
```

Host/tests (this fork's `host/` on `PYTHONPATH` if global editable install
points elsewhere):

```powershell
$env:PYTHONPATH = Join-Path $PWD 'host'
python -m pytest host\tests -q
python tools\udp_receiver.py --data-port 5002 --seconds 10
python tools\spectrum_check.py --data-port 5002 --seconds 5
# Windows 11 desktop spectrum GUI (needs host[gui]); takes the data-port PID lock
python -m stm32spectrum.gui.spectrum_app --board 192.168.1.60 --data-port 5002
# or, after installing the host package: stm32-spectrum spectrum --data-port 5002
```

CMake caches `DAQ_BOARD_IP`; pass `-BoardIp` explicitly when changing address.
Default is `192.168.1.60` (`0xC0A8013C`).

## Firmware rules

- C11, ST HAL, no dynamic allocation, no blocking delays in `App_Loop()`.
- `App_Loop()` polls LwIP and drains up to 16 spectrum blocks per pass: raw mode
  calls `Net_SendBlock()` (v7), spectrum mode feeds `SpectrumAnalysis_FeedBlock()`
  and sends completed frames with `Net_SendSpectrumFrame()` (v9 chunks). Keep it
  non-blocking; never call analysis/FFT from a DMA callback.
- Analyzer config lives in `spectrum_analysis.c/h`; keep `FORMAT`/`FFT`/`WINDOW`/
  `AVG`/`FPS` refused while streaming (`ERR ... BUSY`) and keep `HELLO`/`STATUS`
  reporting active analysis fields. Boot default stays `FORMAT RAW` so v7 tools
  remain compatible; the GUI switches to `FORMAT SPECTRUM`.
- DMA callbacks (`HAL_ADC_ConvHalfCpltCallback`, `HAL_ADC_ConvCpltCallback`,
  `HAL_ADC_ErrorCallback`, defined in `App/Src/spectrum.c`) only copy a half
  into the ring / increment error counters; no `printf` from ISRs.
- The SPSC ring is **drop-newest**: a full ring discards the incoming block and
  increments `dropped`. Never move the consumer index from the producer.
- Do not add work to DMA callbacks that delays copies at up to 3906 blocks/s.
- `Spectrum_Start()` reconfigures ADC1/ADC2/common CCR/DMA2 Stream 0/TIM2 at
  boot because the CubeMX `.ioc` still carries the inherited DAQ pin/peripheral
  setup. Keep `spectrum.c` as the owner of that runtime configuration unless
  the `.ioc` is deliberately regenerated for dual-mode. `DAQBoard.ioc` RCC is
  synced to 216 MHz (PLL M4/N216/P2/Q9, APB1/4, APB2/2, ADC PCLK2/4 = 27 MHz);
  CubeMX generates voltage scale 1, over-drive, `FLASH_LATENCY_7` and preserves
  `SCB_EnableICache()` in `USER CODE BEGIN Init`. Re-run `cubemx.cmd -DryRun`
  then `cubemx.cmd` (click the confirmation) after `.ioc` edits.
- Rate changes are refused while streaming (`RATE BUSY`). 1 MSPS uses 3-cycle
  sampling (requires low impedance source; PA4 jumper works on the bench) and
  reconfigure/restart acquisition because sample time changes; 100/200/500 kSPS
  share 15-cycle sampling and update TIM2 ARR/counter. Keep the 64-block ring
  (status printf over blocking UART takes ~13 ms; ring margin at 1 MSPS ~16 ms).
- Keep the CRC table in RAM (`crc16_init` copies it at `Net_Init`) and unrolled
  byte loop; flash-resident table caused ring drops at ≥500 kSPS.
- `SIG` generator uses DAC1 + TIM6 + DMA1 Stream 5; CubeMX owns DAC/TIM6 init.
  Do not add a second DMA init.
- Do **not** start/stop TIM2 with update interrupt in spectrum mode; TIM2 must
  stay a plain 100 kHz TRGO source. Do not switch ADC1 back to `SWSTART`.
- B1 is active-high on PC13 with external pull-down; keep PC13 input with no
  pull (do not add pull-up).
- USART3 RX is single-byte IRQ with blocking echo; scripted serial writes must
  be paced (~8 ms/char) or characters/echo can drop. UDP acquisition is
  unaffected.
- Do not print from Ethernet/USART RX/DMA ISRs.
- Keep app logic in `App/`; expose small `App_*`, `Spectrum_*`, `Net_*`,
  `UI_*`, `SigGen_*` functions.
- Use `HAL_GetTick()` and unsigned subtraction for timing (`(now - last) >= period`).
- `printf()` goes to USART3 through `__io_putchar()` with unbuffered stdout.
- Do not commit or push unless the user explicitly asks.

## Tools and host

- `tools/udp_receiver.py`: general v1-v7 receiver, validates protocol v7
  spectrum packets and optional CSV capture; raw format expected (send
  `FORMAT RAW` first if needed).
- `tools/spectrum_check.py`: validates rate/CRC and estimates CH0/CH1 lag using
  a common PA4 tone (`--no-setup` for external tone; default `--board 192.168.1.60`);
  raw format expected.
- `stm32spectrum/protocol.py` handles v7 raw, v8 magnitude and v9 magnitude+phase
  spectrum packets plus `HELLO`; `spectrum_client.py` reassembles v8/v9 chunks
  and exposes `SpectrumFrame` (optional `phase_centideg`); `spectrum_math.py`
  decodes dBFS and estimates peak/THD without Qt; `spectrum_traces.py` provides
  marker interpolation/deltas and hold/average trace accumulators.
- `cli.py` provides spectrum-only `stm32-spectrum spectrum/info/status/rate/sig/config`.
  Keep core standard-library-only; Qt stays behind `stm32spectrum.gui`/`[gui]`.
  The spectrum GUI uses `stm32-spectrum spectrum` and holds the UDP data-port PID lock.
- For the common-tone skew proof, wire **PA4 (DAC1_OUT1) to both A0 (PA3) and
  A1 (PC0)**; expect skew near 0 µs (limit ±1 µs) and correlation near 1.
- Host core (`protocol`, `spectrum_client`, `spectrum_math`, `pidlock`, `cli`)
  is standard library only; Qt lives behind `stm32spectrum.gui`/`[gui]`. Only one
  process may own the UDP data port (PID lock).
- `host/packaging` builds `STM32-Spectrum.exe` (spectrum GUI) and `stm32-spectrum-cli.exe`
  (CLI); the release artifact is `STM32-Spectrum-<version>-win64.zip`.
- Host defaults to board `192.168.1.60`; use `--board 192.168.1.50` explicitly
  for an STM32-DAQ board on the same LAN.

## Verification requirements

A firmware change is done only after:
1. `build.cmd` ends with RAM/FLASH table and exit 0.
2. `flash.cmd` reports "Flashed via SWD".
3. `monitor.cmd -Port COM6 -Seconds 6` shows `SPEC` lines at the active rate
   with `drop=0 err=0` (boot default 100 kHz).
4. `python tools\udp_receiver.py --data-port 5002 --seconds 10` shows
   ~391 pps at boot (~100 kSPS/ch), 0 invalid.
5. `python tools\spectrum_check.py --data-port 5002 --seconds 5` passes
   (needs PA4→A0/A1 wiring; for 1 MSPS test `RATE 1000000` first, optionally
   `--tone-hz 31250`).
6. On-board FFT: with `FORMAT SPECTRUM` and PA4 tone, verify v9 chunks/frames
   at 100 kSPS and 1 MSPS (peak frequency within one bin, dBFS calibrated,
   CH0/CH1 match, phase near 0°, 0 board drops), then restore/verify `FORMAT RAW` v7.
7. `python -m pytest host\tests` passes for host changes (includes v7/v8/v9
   protocol, reassembly/client, trace/marker math and offscreen PySide6 GUI tests); run
   OpenSpec validation (`openspec validate --specs --strict`) after spec/doc
   changes.

## Layout

```text
App/Inc, App/Src          spectrum.c, spectrum_analysis.c, app.c, net_udp.c, ui.c, sig_gen.c, num_parse.h
Core/                     CubeMX-generated startup, clock, USART3, IRQ, HAL MSP
LWIP/                     CubeMX-generated LwIP init + ethernetif
Drivers/, Middlewares/    local only (fetch-deps), git-ignored
DAQBoard.ioc              CubeMX hardware source (clock, pins, DAC/TIM6, LwIP)
scripts/                  build/flash/monitor/debug/probe/cubemx/package
tools/                    udp_receiver.py, spectrum_check.py (raw v7)
host/                     Python host core/CLI/GUI + tests (spectrum-only)
  stm32spectrum/protocol.py, spectrum_client.py, spectrum_math.py, spectrum_traces.py
  stm32spectrum/cli.py         spectrum-only CLI
  stm32spectrum/gui/spectrum_window.py, spectrum_app.py  PySide6 spectrum GUI
  stm32spectrum/pidlock.py, paths.py  data-port PID lock
  packaging/              PyInstaller specs + portable Windows release builder
docs/                     spectrum docs (plan, roadmap, protocol, ADC, pinout, boards)
openspec/                 spectrum specs + change archive
CMakeLists.txt            STM32_Spectrum build definition (links libm for FFT)
```
