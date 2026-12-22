# Proposal

## Why

Real spectrum analyzers provide Default/Auto set controls, a visible crosshair
cursor, selectable view panels and correct waterfall orientation. The current
GUI lacks Default/Auto actions, draws the waterfall transposed (history along X
due to pyqtgraph's default column-major ImageItem), shows only a text cursor
readout without crosshair lines, and cannot hide individual views.

## What Changes

- Add **Default** (restore default analyzer/display settings and re-apply if
  connected) and **Auto** (fit vertical scale to the selected trace and reset
  to full span) buttons.
- Add visible crosshair **Cursor** toggle with vertical/horizontal lines on the
  spectrum plot, selected-trace horizontal readout and frequency/dB cursor label.
- Fix waterfall orientation: `ImageItem(axisOrder="row-major")` so frequency is
  X and history/time is Y with existing axis labels.
- Add **Spectrum view**, **Waterfall view** and **Marker view** checkboxes to
  hide/show those views (markers hide table + plot lines/labels).
- Tests for Default/Auto, cursor crosshair, view toggles and waterfall
  orientation; docs update.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `spectrum-gui`: Default/Auto controls, crosshair cursor, view visibility
  toggles and corrected waterfall orientation.

## Impact

- `host/stm32spectrum/gui/spectrum_window.py`, `host/tests/test_spectrum_gui.py`,
  docs. Host-only; no firmware/protocol changes.
