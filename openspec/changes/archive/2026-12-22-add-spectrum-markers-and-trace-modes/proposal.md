# Proposal

## Why

The M4 spectrum GUI displays CH0/CH1 spectra and phase, but operators cannot
place numbered frequency/dB markers, compare marker deltas, or retain
max/min/average traces for signal-hunting and drift measurements. These are
host-side analysis features that operate on the calibrated v8/v9 magnitude
frames without changing firmware or the wire protocol.

## What Changes

- Add up to 8 numbered markers (`M1`..`M8`) on the spectrum plot:
  - place by Peak Marker button or click-to-add marker mode
  - calibrated marker frequency/dBFS with parabolic bin interpolation
  - marker table with channel, frequency, dBFS, Δfrequency and ΔdB relative to
    the first marker (true calibrated trace difference; dBFS/dBc offset cancels)
- Add per-channel (CH0/CH1) trace accumulators:
  - Max Hold (per-bin maximum dBFS) with visibility toggle/reset
  - Min Hold (per-bin minimum dBFS) with visibility toggle/reset
  - Average trace over a configurable rolling window of frames (linear-power
    average, default 16, 1–256) with visibility toggle/reset
- Export CSV with max/min/avg trace columns and marker metadata comments; PNG
  screenshot includes markers/traces.
- Add pure-Python trace/marker math tests and offscreen GUI tests.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `spectrum-gui`: adds numbered markers/deltas, max/min hold, average trace and
  export support.

## Impact

- New host module `host/stm32spectrum/spectrum_traces.py` (stdlib only).
- `host/stm32spectrum/gui/spectrum_window.py` UI/trace/marker wiring.
- New/updated tests: `test_spectrum_traces.py`, `test_spectrum_gui.py`, docs.
- No firmware/protocol change; board can remain running v1.3.0.
