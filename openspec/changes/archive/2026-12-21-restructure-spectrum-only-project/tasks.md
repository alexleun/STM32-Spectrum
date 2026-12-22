# Tasks

## 1. Firmware restructure

- [x] 1.1 Remove inherited DAQ modules (`acq`, `acq_ring`, `clock_sync`, `dio`), boot directly into `Spectrum_Start()` from `App_Init()`, move HAL ADC callbacks into `spectrum.c`, and simplify `app`/`net_udp`/`ui` to spectrum-only control/status/protocol v7; verify `build.cmd -Clean` produces `STM32_Spectrum.elf/.bin/.hex` with no warnings.
- [x] 1.2 Rename firmware target/banner/HELLO identity to STM32-Spectrum/`stm32-spectrum`, update build/flash/debug/package scripts, remove host `MODE` helper, and verify build + host pytest pass.

## 2. Cleanup docs/tools/specs

- [x] 2.1 Remove inherited DAQ-only tools (`adc_check`, `adc_skew`, `bench_multiboard`, `stream_lifecycle`), examples, old docs and obsolete specs/archives; keep `udp_receiver.py`, `spectrum_check.py`, host core/GUI framework/tests, and rewrite README/AGENTS/spectrum docs/specs.
- [x] 2.2 Verify `openspec validate --specs --strict` passes (6 specs) and remove generated caches/build/compile_commands artifacts after final bench verification.

## 3. Bench verification

- [x] 3.1 Flash `STM32_Spectrum` via SWD; verify boot banner/HELLO/STATUS report spectrum-only and board IP `192.168.1.60`; verify `SPEC` serial status at ~100 kSPS, `drop=0 err=0`.
- [x] 3.2 Capture v7 stream (`udp_receiver.py`, 390.9 pps, 100.07 kSPS/ch, 0 invalid) and run common-tone `spectrum_check.py` (391.0 pps, 100.08 kSPS/ch, 0 invalid, correlation 1.0000, skew -0.0000 us, PASS).
