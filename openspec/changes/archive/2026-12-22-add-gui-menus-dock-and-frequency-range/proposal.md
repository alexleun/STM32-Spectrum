# Proposal

## Why

The GUI accumulated many checkboxes/buttons in horizontal rows, consuming
screen space and lacking standard Windows menu items. Operators also need a
custom frequency span (for example 10–50 kHz), and using only the spectrum view
(hiding waterfall/marker table) must not make Peak Marker or click-to-add
markers fail.

## What Changes

- Reorganize controls into a compact right-side dockable/scrolling
  **Setup & Display** panel; keep the plot area large.
- Add standard menu bar:
  - **File**: Export CSV, Save Screenshot, Exit
  - **Setup**: Show Controls Panel, Default Settings, Auto Set, Clear Traces,
    Clear Markers
  - **View**: checkable Spectrum, Waterfall, Phase, Marker Table, Legend, Cursor
  - **Help**: About STM32-Spectrum
- Add an always-visible top toolbar with key controls: Connect && Start, Stop,
  Default, Auto.
- Replace fixed span presets with Frequency Start/Stop (kHz) controls plus a
  **Full span** button; apply the range to spectrum, phase and waterfall plots.
- Decouple marker overlays from the marker table/view toggle so Peak Marker and
  click-to-add work while only the spectrum view is visible.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `spectrum-gui`: standard menus/toolbar, dockable setup panel, custom
  frequency range, marker overlay independence.

## Impact

- `host/stm32spectrum/gui/spectrum_window.py`, `host/tests/test_spectrum_gui.py`,
  docs. Host-only; no firmware/protocol changes.
