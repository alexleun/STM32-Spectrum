# Proposal

## Why

During the current development phase the NUCLEO board is used directly without
an analog front-end/interface circuit. A function generator (for example
AFG3101C set to 2.0 Vpp, 1.0 V offset, swept 100 mHz–3.7 MHz) connected to A0
produces a combined generator + cable + STM input/ADC frequency-response curve
in the HF GUI Max hold trace.

That curve is useful as a relative response calibration, but the raw response
changes with source, wiring, input network and when comparing against a real
spectrum analyzer. Operators need to:

- save the current Max hold trace as a reusable response calibration file; and
- adjust the compensation calculation at any time (reference level, strength,
  offset, smoothing and gain/cut limits) without altering raw data.

## What Changes

- Add a stdlib response-calibration/compensation core module:
  - versioned `*.spectrum-response.json` response files containing raw
    channel Max hold dBFS values and frame metadata;
  - user-adjustable compensation calculation with reference mode (Max response,
    fixed dBFS, or chosen frequency), strength 0–100%, offset dB, smoothing
    bins, and max boost / max cut clamps;
  - linear interpolation to the live FFT bins, DC-bin bypass and zero
    correction outside the calibrated frequency range.
- Add GUI support in both production and HF windows:
  - **Save Max Hold...** saves raw uncompensated Max hold for the selected live
    trace channel (CH0/CH1 production, CH0 HF) and fails visibly if no Max hold
    data exists;
  - **Compensation** panel with Load Calibration / Clear / Enable and editable
    calculation controls; live changes immediately re-render corrected live
    data;
  - compensation applies to live spectrum curves, peak/cursor readouts, marker
    readings/deltas, live Max/Min/Average trace display and CSV export while
    raw frames, reference captures and saved waterfall logs remain raw;
  - compensation settings and optional embedded calibration persist in project
    files;
  - warnings/status when calibration is missing, invalid, wrong GUI/channel or
    reference frequency is outside the calibrated range.
- Add core and offscreen GUI tests plus README/host README/release docs.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `spectrum-gui`: production Max hold calibration capture and adjustable
  frequency-response compensation.
- `spectrum-high-frequency`: HF CH0 Max hold calibration and adjustable
  response compensation for the HF GUI.

## Impact

- Host only; no firmware or wire protocol changes.
- New pure-Python module `host/stm32spectrum/spectrum_compensation.py`; GUI
  changes in `spectrum_window.py` and `spectrum_hf_window.py`; optional
  compensation project section.
- Raw captured frames, reference captures and waterfall logs are never rewritten
  by compensation.
