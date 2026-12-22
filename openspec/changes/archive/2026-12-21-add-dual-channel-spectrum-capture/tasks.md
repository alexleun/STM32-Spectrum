# Tasks

## 1. New-board baseline bring-up

- [x] 1.1 Fetch local ST HAL/CMSIS/LwIP dependencies, build the inherited baseline and run host tests; verify `build.cmd` exits 0 with RAM/FLASH table and the baseline host test suite passes. Result: build OK (RAM 89960 B / 27.45%, FLASH 74372 B), 231 host tests passed.
- [x] 1.2 Flash the inherited baseline via SWD on the new NUCLEO-F746ZG, confirm serial monitor status, ping, HELLO and a UDP capture; record probe/COM/board identity in the session report. Result: new board ST-LINK FW V2J39M27, VCP COM6, MBED E:, board 192.168.1.50 (probe SN/MAC recorded privately); monitor 10000 Hz, 250 pps, drop=0 err=0; capture (port 5002) 1245 pkts, 0 invalid, 10.01 kSPS/ch, VREF 1495-1502.

## 2. Spectrum acquisition firmware

- [x] 2.1 Add `App/Inc/spectrum.h` and `App/Src/spectrum.c` implementing ADC1+ADC2 regular simultaneous mode on A0/CH0 (PA3/IN3) and A1/CH1 (PC0/IN10), TIM2 TRGO update hardware trigger at 100 kSPS, circular 512-word word-aligned DMA on `ADC->CDR`, 256-frame paired blocks and a 32-block drop-newest SPSC ring; verify `build.cmd` compiles and RAM/FLASH map stays within budget. Result: build OK 0 warnings, RAM 126504 B / 38.61%, FLASH 81156 B; 1056 B v7 packets verified 391 pps / 100.1 kSPS/ch.
- [x] 2.2 Add spectrum clock validation, start/stop, stats, fault and callback dispatch; snapshot/restore the CubeMX DAQ ADC1/CCR/DMA configuration and timer period so `MODE DAQ` restores the inherited 17-channel acquisition; verify build and a `MODE SPECTRUM` -> `MODE DAQ` round-trip on the bench still produces valid v6 DAQ packets with 0 drops. Result: round-trip verified; DAQ monitor 10000 Hz drop=0 err=0, v6 capture 250.3 pps, 0 invalid, 0 board drops.
- [x] 2.3 Add mode orchestration in `app.c`/`app.h` (boot default DAQ, `App_SetMode`, active-mode rate/descriptors/fault/stats, ring drain dispatch) and route `acq.c` HAL callbacks to the active mode; verify build and serial banner/status on both modes. Result: serial `mode`/`status` verified in spectrum mode; boot/HELLO default DAQ.

## 3. Control plane, protocol v7 and diagnostics

- [x] 3.1 Add `MODE` command handling, mode-aware `RATE`, `STATUS`, `HELLO` and `SYNC` refusal in `net_udp.c`/`udp.h`, plus `Net_SendSpectrumBlock()` emitting 1056-byte v7 packets with 32-byte header, 1024-byte CRC-covered payload and `channels=2`, `frames=256`, `rate=100000`; keep DAQ v6 output unchanged; verify build and serial CLI `mode` behavior. Result: `MODE`, `MODE BUSY` while streaming, `RATE 100000`/reject, `SYNC` refusal, v7/ v6 packets all verified.
- [x] 3.2 Update `ui.c` banner, compact/dashboard status line, detailed status and CLI commands (`mode`, `rate`, `debug fault`) to report the active mode's descriptors, rate and counters; verify serial status shows spectrum 100 kSPS and block/drop/error counters. Result: serial `[t] SPEC ~100 kHz blk=... drop=... err=...` and `debug stall 1000` -> `acq_drop=360`; `debug fault` -> `FAULT: TEST fault`.
- [x] 3.3 Document protocol v7 packet layout, MODE/RATE/HELLO/STATUS behavior and spectrum mode in `docs/UDP_PROTOCOL.md`, `docs/ADC_CONFIG.md`, `docs/PINOUT.md`, `docs/SPECTRUM_PLAN.md`, `docs/ROADMAP.md`, README and AGENTS notes; verify docs match bench behavior.

## 4. Host protocol, tools and tests

- [x] 4.1 Extend `host/stm32daq/protocol.py`, `client.py` and `interp.py` to accept v7 packets (no DIO trailer, `(CH0,CH1)` layout), keep `PROTOCOL_VERSION=6` default and legacy v1-v6 decode/build unchanged, and treat DIO capability as v6 only; verify new protocol tests plus full host suite pass. Result: 238 tests passed with fork `host/` on `PYTHONPATH`.
- [x] 4.2 Add `tools/spectrum_check.py` to capture v7 streams, validate header/CRC/sequence/length, report rates/statistics and measure CH0/CH1 lag with common-tone cross-correlation; extend `tools/udp_receiver.py` to accept v7 and omit VREF/trailer handling when absent; add a `v7_packet_1056.bin` fixture and unit tests for v7 encode/decode/rejection and lag estimation; verify pytest passes.
- [x] 4.3 Verify the host/tools against a live spectrum stream and simulator/unit fixtures; record capture CSVs/checks and ensure existing DAQ v6 capture and tools still pass. Result: live v7 validated by `spectrum_check.py` and `udp_receiver.py`; live DAQ v6 still validated.

## 5. Bench verification of M2

- [x] 5.1 Flash the updated firmware and verify `MODE`, `HELLO` (proto 7, ch=2, frames=256, rate=100000, dio=0) and `STATUS` in spectrum mode; capture 10 s on the new board and confirm ~390.6 pps, 100 kSPS/channel, 1056-byte v7 datagrams, 0 invalid, 0 drops. Result: final image 1953 packets / 499968 frames in 5 s, 390.8 pps, 100.05 kSPS/ch, 1056 B, invalid 0, lost 0, drops 0.
- [x] 5.2 Verify the TIM2 TRGO hardware trigger route on hardware by measured 100 kSPS cadence and absence of software SWSTART/TIM2 ISR activity in spectrum mode; record evidence (register/rate checks). Result: TIM2 TRGO update + ADC1 T2_TRGO rising configured; measured ~100.05 kSPS/ch with no TIM2 update interrupt enabled; 0 drops.
- [x] 5.3 Wire PA4 DAC common tone to A0 and A1, run `tools/spectrum_check.py` for a common-tone capture and confirm CH0/CH1 zero systematic sample lag/simultaneous sampling; record measured lag/amplitude statistics. Result: PA4 5 kHz sine -> A0+A1, 5 s capture: CH0 60..3638, CH1 60..3649, correlation 1.0000 at lag -0.0000 samples, CH1 vs CH0 skew **+0.0002 µs** (limit ±1 µs); PASS.
- [x] 5.4 Switch back to DAQ mode and verify inherited 17-channel v6 stream regressions (10 kSPS/ch, 0 invalid, 0 drops) and baseline smoke checks; record results. Result: `MODE DAQ` -> HELLO proto=6 ch=17; monitor 10000 Hz drop=0 err=0; 3 s capture 250.3 pps, 0 invalid, 0 board drops; final image reflashed and left in boot-default DAQ mode.

## Workflow follow-up

- Archive the change with synced specs once bench verification is complete and reviewed.
- Keep inherited DAQ mode as the boot/reference path until higher-rate spectrum work is proven.
