# Tasks

## 1. HF firmware variant

- [x] 1.1 Add opt-in HF build option/target (`SPECTRUM_HF_SINGLE` via `build.cmd -Hf` / `flash.cmd -Hf`) that reuses the validated single-channel triple/dual interleaved acquisition and mono FFT path while leaving production `STM32_Spectrum` defaults untouched.
- [x] 1.2 Set HF boot defaults to single-channel triple interleaved, 5.4 MSPS @216 MHz/27 MHz ADC, FORMAT SPECTRUM FFT 1024 fps 15, with idle-only `ADCMODE`/`CLOCK`/`RES`/`RATE` commands and truthful `HELLO`/`STATUS` telemetry; expose 7.2 MSPS/144 MHz as experimental.
- [x] 1.3 Verify HF firmware build, flash on trial board `.61`, 5.4 MSPS spectrum stream (~15 fps, negligible drops), 7.2 MSPS experimental behavior, and restore/verify release firmware defaults on the board.

## 2. Cloned High-Frequency GUI

- [x] 2.1 Clone `spectrum_window.py`/`spectrum_app.py` into `spectrum_hf_window.py`/`spectrum_hf_app.py` with shared data-port PID lock, single CH0-only spectrum/waterfall/readouts/markers/traces and no CH1/phase/diff/ratio/CH1-waterfall controls.
- [x] 2.2 Add HF profile controls (5.4 max, 3.6/4.8 dual-interl fallbacks, 7.2 experimental; clock/resolution/rate/FFT/window/avg/fps; Connect/Start, Stop, Default, Auto) and command sequencing (`ADCMODE`/`CLOCK`/`RES`/`RATE`/`FORMAT`/analyzer) with clear error when firmware lacks HF commands.
- [x] 2.3 Extend frequency Start/Stop kHz controls and Full span to active Nyquist (1800/2700/3600 kHz), dynamic limits per profile, kHz marker table, in-plot marker anchoring and range-limited Peak Marker; keep CSV/PNG export for CH0-only.
- [x] 2.4 Add CLI `stm32-spectrum hf` (lazy Qt import), packaging target/spec for `STM32-Spectrum-HF.exe` in the portable release ZIP, and update README/host README/CHANGELOG/RELEASE_NOTES with HF usage and `.61` trial-board guidance.

## 3. Tests, bench verification and docs

- [x] 3.1 Add offscreen pytest coverage for HF profile command order, CH0-only widget absence, high-frequency range 0–2700 kHz/dynamic limits, marker range/kHz/anchor, export, PID lock and CLI `hf` dispatch.
- [x] 3.2 Run host tests, HF firmware build/flash/live spectrum smoke at 5.4 MSPS on `.61`, portable packaging check (including HF exe smoke), OpenSpec strict validation, then restore board to release defaults.
- [x] 3.3 Update `docs/adc_limit_trial/`/`docs/ADC_CONFIG.md`/`ROADMAP.md` with HF mode status and archive this change after verification.
