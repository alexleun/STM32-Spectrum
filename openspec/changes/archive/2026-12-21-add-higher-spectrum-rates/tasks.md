# Tasks

## 1. Firmware rate presets and generator range

- [x] 1.1 Extend `spectrum.c/h` with presets 100000/200000/500000/1000000, TIM2 ARR/counter update on `Spectrum_SetRate()`, conversion-budget validation, and update `net_udp.c`/`ui.c` rate error messages; verify `build.cmd` succeeds with no warnings. Result: build OK (RAM 105856 B / 32.30%, FLASH 67964 B / 6.48%); 216 MHz clock, ADC 27 MHz PCLK2/4, 15-cycle for ≤500 kSPS and 3-cycle for 1 MSPS, 64-block ring, RAM CRC table, 16-block drain batch.
- [x] 1.2 Raise PA4 generator limit in `sig_gen.c` to 31.25 kHz (32-point table at 1 MSPS update) and update docs/help; verify build. Result: `SIG FREQ 31250` accepted, generator used for all rate bench tests.

## 2. Host/tools/tests

- [x] 2.1 Update host `protocol.py` v7 rate validation to the supported preset set; update `tools/udp_receiver.py` and `tools/spectrum_check.py` to validate/use any preset rate (and optimize Python CRC/tool capture if needed); add protocol/tool tests; verify host pytest passes. Result: 237 host tests passed; tools derive rate from HELLO/packets and support 100k-1M.
- [x] 2.2 Update README/AGENTS/ADC_CONFIG/UDP_PROTOCOL/ROADMAP for higher rates and 31.25 kHz generator; update docs with measured results. Result: docs updated; `.ioc` RCC sync note recorded.

## 3. Bench verification

- [x] 3.1 Flash `STM32_Spectrum`; verify `RATE` accepts 100000/200000/500000/1000000, refuses while streaming/bad values, and `HELLO`/`STATUS` report active rate. Result: presets accept; bad 300000 returns `ERR RATE (...)`; `RATE 500000` while streaming returns `ERR RATE BUSY`.
- [x] 3.2 For each rate, capture v7 stream with board PA4 tone (31.25 kHz), verify rates, 0 invalid, 0 board drops, and `spectrum_check.py` skew near 0 us. Result: 100k 391.3 pps / 100.17 kSPS/ch skew 0.0000; 200k 781.7 pps / 200.12 kSPS/ch skew 0.0000; 500k 1954.0 pps / 500.23 kSPS/ch skew +0.0001; 1M 3907.1 pps / 1000.22 kSPS/ch skew +0.0000; all invalid 0, lost 0, acq_drop=0, PASS.
- [x] 3.3 Archive change with synced specs and leave board in default 100 kSPS spectrum mode. Result: archived; board returned to `RATE 100000` for final check; monitor shows Clock 216 MHz.
