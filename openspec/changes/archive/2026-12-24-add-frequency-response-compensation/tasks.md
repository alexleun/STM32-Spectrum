# Tasks

## 1. Response calibration and compensation core

- [x] 1.1 Add `host/stm32spectrum/spectrum_compensation.py` with versioned `*.spectrum-response.json` save/load/validation and `CompensationSettings` validation/defaults.
- [x] 1.2 Implement smoothing, reference modes (max/fixed/frequency), strength/offset/boost/cut clamping, DC bypass and live-bin interpolation/outside-range zero correction.
- [x] 1.3 Add pure-Python tests for response files, all calculation modes, interpolation, clamps, validation errors and raw calibration round trips.

## 2. Production GUI integration

- [x] 2.1 Add Save Max Hold (selected live trace channel CH0/CH1) and Load/Clear compensation actions plus docked Compensation panel with all adjustable calculation controls and status.
- [x] 2.2 Apply compensation to production live spectrum curves/peak/cursor/marker readings/hold-average trace renders and CSV export while leaving raw frames, reference captures and waterfall logs unchanged.
- [x] 2.3 Persist compensation settings and optional embedded calibration in project files; validate disabled/missing calibration and show visible errors without stream disruption.

## 3. HF GUI integration

- [x] 3.1 Add HF Save Max Hold (CH0 only), Load/Clear compensation actions and Compensation panel with adjustable controls.
- [x] 3.2 Apply compensation to HF CH0 spectrum/readouts/markers/traces/CSV, keep raw HF captures/waterfall unchanged, and persist HF compensation project settings/calibration.
- [x] 3.3 Add error handling for missing Max hold data, invalid/wrong-GUI/channel calibration files and out-of-range reference frequencies.

## 4. Tests, docs and verification

- [x] 4.1 Add offscreen production GUI tests for max-hold save/load, adjustable formula side effects, corrected readouts/markers/traces/CSV, project persistence and error paths.
- [x] 4.2 Add offscreen HF GUI tests for CH0 calibration/compensation, adjustable settings, raw data preservation and error paths.
- [x] 4.3 Update README/host README/CHANGELOG/RELEASE_NOTES and OpenSpec specs; run host tests and OpenSpec strict validation before archiving.
