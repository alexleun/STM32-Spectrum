# Proposal

## Why

Clicking Peak marker currently finds the same global peak every time, so a
second click adds M2 on top of M1 rather than showing the second-highest peak.
Operators need Peak marker to walk down distinct peaks (M1 highest, M2
second-highest, ...) to identify harmonics, spurs or secondary tones.

## What Changes

- Add `find_next_peak` to `spectrum_traces.py`: local-maximum detection that
  excludes bins within a small separation of existing markers on the selected
  channel, with a fallback to the highest unmarked bin on flat spectra.
- Peak Marker button now adds the next-highest distinct local peak on the
  selected CH0/CH1 trace; M1 is the global peak, M2 the second-highest, etc.
- Status line reports the added marker frequency/dBFS; existing marker table
  and M1-relative deltas remain unchanged.
- Tests for second/third peak selection and GUI repeated Peak Marker clicks.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `spectrum-gui`: Peak Marker selects successive distinct local peaks.

## Impact

- `host/stm32spectrum/spectrum_traces.py`, `gui/spectrum_window.py`,
  `host/tests/test_spectrum_traces.py`, `host/tests/test_spectrum_gui.py`.
- Host-only; no firmware/protocol changes.
