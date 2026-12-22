# Tasks

## 1. Trace and marker math

- [x] 1.1 Add `host/stm32spectrum/spectrum_traces.py`: calibrated marker readout with parabolic interpolation, peak-bin search, marker delta, per-channel max/min hold and linear-power rolling average accumulator.
- [x] 1.2 Add `host/tests/test_spectrum_traces.py` covering markers/deltas, peak search, holds, rolling linear-power average, window changes and reset.

## 2. GUI integration

- [x] 2.1 Add trace/marker controls, marker table/plot graphics, click-to-add marker mode, peak marker, clear actions and CH0/CH1 trace channel selector to `SpectrumWindow`.
- [x] 2.2 Add Max Hold / Min Hold / Avg Trace overlay curves with visibility toggles and Clear traces; update them on every frame and honor log-axis slicing.
- [x] 2.3 Extend CSV export with marker metadata comments and `max_hold_dbfs,min_hold_dbfs,avg_dbfs` columns; add/update offscreen GUI tests for markers, deltas, holds, average and clear actions.

## 3. Documentation and verification

- [x] 3.1 Update README/host README/docs for markers, hold and average traces; run host tests and live GUI smoke; validate and archive change.
