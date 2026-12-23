# Tasks

> Status: **SUSPENDED (2026-12-23)** — hardware development deferred; do not
> apply tasks 2.x/3.x until this change is reopened.

## 1. Document requirements, topology and BOM

- [x] 1.1 Create `docs/AFE_M5.md` with the per-channel schematic/topology (connector, range/coupling, protection, bias, buffer, 4th-order anti-alias filter, ADC drive, decoupling), starter BOM and breadboard wiring/test-point notes.
- [x] 1.2 Record acceptance targets and the bench measurement matrix (bias, gain/offset, flatness, noise floor, THD/SFDR/ENOB, crosstalk, alias rejection, input impedance, max input/protection, 1 MSPS settling).
- [x] 1.3 Update README/ROADMAP/SPECTRUM_PLAN links to `docs/AFE_M5.md` while keeping M5 marked planned/in progress.

## 2. Build and bring up prototype

- [ ] 2.1 Procure parts and build two identical analog channels on breadboard/perfboard with jumpers for AC/DC coupling and 1x/10x range; add labelled test points.
- [ ] 2.2 Power from NUCLEO 3.3 V with 100 nF per supply pin + 10 µF bulk; verify bias ~1.65 V, quiescent current and DC output with ADC disconnected.
- [ ] 2.3 Connect outputs to PA3/PC0 with series resistors; verify no ADC overrange/fault in raw v7 and `FORMAT SPECTRUM` captures with shorted inputs.

## 3. Characterize and calibrate

- [ ] 3.1 Measure frequency response 10 Hz–2 MHz, -3 dB cutoff, 1 MHz attenuation, input impedance, direct/attenuated max input and clamp behavior.
- [ ] 3.2 Measure spectral performance with the on-board FFT at 100 kSPS and 1 MSPS: noise floor, THD/SFDR/ENOB at 1 kHz/10 kHz/31.25 kHz, CH0/CH1 crosstalk and above-Nyquist alias rejection; compare to the bare NUCLEO baseline.
- [ ] 3.3 Derive gain/offset calibration from known-amplitude tones, verify calibrated dBFS within ±1 dB end-to-end, and record all results in `docs/AFE_M5.md` (with photos/scope notes if available).
- [ ] 3.4 If calibration constants are needed, document the correction and add a small host/firmware calibration note or task; otherwise leave v7/v8/v9 unchanged.
- [ ] 3.5 Update documentation/release notes with measured M5 results and archive this change.
