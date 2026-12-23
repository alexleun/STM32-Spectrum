# Tasks

## 1. Planning, bench setup and M5 suspension

- [x] 1.1 Create `docs/adc_limit_trial/README.md`, `PLAN.md`, `RESULTS.md` with initial desk findings, phased test matrix and results template.
- [x] 1.2 Suspend M5 analog front-end work in roadmap/plan/AFE docs and park the active `add-analog-front-end-m5` change as suspended.
- [x] 1.3 Record new trial board probe state (COM7, MBED `E:`) and note no reply at `.60`; plan distinct trial IP (`.61`) without recording serial/MAC in public docs.
- [x] 1.4 Verify F7 reference manual/HAL details for triple-mode DMA access modes 1/2/3, ADC3 pin/clock mapping and 36 MHz clock-tree path (SYSCLK 144/APB2 72/div2) before coding.

## 2. Trial firmware gating and dual-channel ceiling

- [x] 2.1 Add opt-in CMake/build flag `SPECTRUM_TRIAL_LIMITS` (default OFF) and confirm production build/behavior/tests remain unchanged.
- [x] 2.2 Add trial idle-only rate/preset and clock-profile selection plus truthful `HELLO`/`STATUS` telemetry; update trial bench tooling as needed.
- [x] 2.3 Flash trial board with `.61`, baseline release smoke, then sweep Phase A 1.0/1.2/1.5/1.8 MSPS/ch at 27 MHz ADC clock (captured 3 s per point with RESET counters; saturation/drop trends conclusive), recording stream/drop/error/FFT results.
- [x] 2.4 Implement/evaluate 36 MHz ADC clock profile (SYSCLK 144 MHz/APB2 72 MHz/ADC `/2`) and sweep up to 2.4 MSPS/ch; measure Ethernet/ring/CPU limits and fallback options.

## 3. Single-channel high-speed and triple-ADC characterization

- [ ] 3.1 Verify F7 dual/triple interleaved mode support and implement trial single-channel ADC1+ADC2 dual-interleaved path (3.6 MSPS @27 MHz, 4.8 MSPS @36 MHz); measure ordering, spurs/skew/ENOB and raw/MTU packet streaming.
- [ ] 3.2 Implement trial ADC3 bring-up and single-channel ADC1+ADC2+ADC3 triple-interleaved path (5.4 MSPS @27 MHz, 7.2 MSPS @36 MHz); measure ordering/skew, spurs/ENOB and maximum usable rate.
- [x] 3.3 Implement/evaluate LAN bandwidth-reduction options: on-board FFT/decimation implemented and measured; 12-bit packing, MTU blocks, burst capture and rate/channel reduction evaluated and documented in RESULTS.
- [ ] 3.4 Implement trial low-rate then high-rate triple regular-simultaneous 3-channel probe; verify three-channel ordering/DMA packing with a known input signal and transport-limited maximum rate.
- [ ] 3.5 Measure frequency response/alias/SNR/THD/ENOB with PA4 (low tones) and external generator (up to Nyquist); explicitly resolve the 2.7 MHz claim at 12-bit vs reduced resolution vs overclock.
- [ ] 3.6 Optional after legal-mode approval: isolate out-of-spec 54 MHz ADC clock / overclock stretch experiment; label unsupported and never default-on.

## 4. Results, decision and verification

- [x] 4.1 Fill `docs/adc_limit_trial/RESULTS.md` and update `docs/ADC_CONFIG.md`, `docs/SPECTRUM_PLAN.md`, `docs/ROADMAP.md` with measured limits/verdict.
- [ ] 4.2 Run host tests, firmware build/flash/stream/FFT checks on the trial board (restore release defaults), validate OpenSpec strictly, and archive or split follow-up production change based on decision.
