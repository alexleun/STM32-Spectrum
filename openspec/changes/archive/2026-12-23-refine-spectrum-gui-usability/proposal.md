# Proposal

## Why

Operators using both the production dual-channel GUI and the single-channel HF
GUI need clearer marker management and frequency readouts across the expanded
frequency range (up to 2700/3600 kHz in HF mode):

- Marker rows could not be selected individually; only Clear markers existed.
- Frequency readouts were fixed to kHz even at low Hz or MHz-range values.
- The HF GUI had no way to hide the live CH0 curve while comparing Max hold,
  Min hold and Average traces.

## What Changes

- Format spectrum frequencies automatically as Hz, kHz or MHz in marker labels,
  marker table cells, cursor/peak readouts and status text.
- Allow selecting a marker row in the marker table, highlighting its plot line
  and deleting only that marker with a Delete marker button or Delete key;
  Clear markers still removes all markers.
- Add a `CH0 live` checkbox in the HF GUI to hide the live CH0 trace while
  keeping selected Max/Min/Average traces visible.
- Update README, host README, changelog, release notes, roadmap, trial/ADC docs
  and main OpenSpec specs.

## Capabilities

### Modified Capabilities

- `spectrum-gui`: automatic frequency units and individual marker selection and
  deletion.
- `spectrum-high-frequency`: HF Nyquist marker behavior with automatic units,
  marker deletion and the CH0 live trace toggle.

## Impact

- Host GUI only (`spectrum_window.py`, `spectrum_hf_window.py`) plus tests and
  documentation; firmware, protocol and production defaults are unchanged.
