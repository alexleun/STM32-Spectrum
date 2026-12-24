# Proposal

## Why

Operators currently lose GUI setup between sessions: analyzer, display, trace,
marker and view controls must be re-entered manually. They also cannot compare a
live spectrum against a previously captured spectrum because export is one-way
CSV/PNG only.

Two persistent workflows are needed:

- Save all GUI settings as a project file and reload them later (including
  markers and analyzer controls) in the production dual-channel GUI and the
  single-channel HF GUI.
- Save the current spectrum frame as a capture file and load it back as a
  toggleable reference channel overlay to compare with live data.

## What Changes

- Add a shared pure-Python project/reference serialization module with versioned
  JSON schemas and validation for both GUIs.
- Add **Save Project... / Load Project...** to the production and HF GUIs:
  - project file stores board address, channel names, analyzer/profile settings,
    display and frequency range settings, trace toggles/average window, view
    toggles, marker settings and marker annotations;
  - loading restores the complete GUI state, applies the analyzer/profile to a
    connected board while preserving stream state, and leaves state untouched
    on invalid or incompatible files.
- Add **Rename Channels...** to both GUIs so operators can give live and
  reference channels custom display names; names persist in project files and
  update checkboxes, legend labels, peak/cursor readouts, marker table/labels
  and exports.
- Add a marker-channel selector to both GUIs with live and reference channels,
  including **Ref CH0/Ref CH1** in production and **Ref CH0** in HF, so markers
  can be placed on a reference capture and compared against live channels
  through M1-relative deltas.
- Add quick-access toolbar buttons for **Peak marker**, channel display
  enable/disable, view enable/disable (Spectrum/Waterfall/Markers/Phase where
  present) and **Max hold / Min hold** enable/disable, kept synchronized with
  the existing panel checkboxes and custom channel names.
- Add configurable **waterfall history duration** (1–86400 s), absolute
  timestamp axis toggle, versioned **Save/Load/Clear Waterfall** logging files
  with adaptively bounded timestamped history for long site-walk sessions,
  colourful selectable waterfall colour maps and a toggleable colour legend.
- Add **Save Reference Capture... / Load Reference Capture... / Clear
  Reference** and a **Reference** visibility toggle to both GUIs:
  - capture saves the current spectrum frame metadata, CH0/CH1 magnitude codes
    and optional phase in a versioned JSON file;
  - loading draws the captured spectrum as dashed reference overlay trace(s) on
    the frequency axis, respecting dBFS/dBc normalization and log-axis display;
  - HF captures are CH0-only while production GUI overlays available CH0/CH1
    channels.
- Add standard-library and offscreen GUI tests and update host/release docs.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `spectrum-gui`: production GUI project settings save/load and reference
  capture overlay.
- `spectrum-high-frequency`: HF GUI project save/load and CH0 reference capture
  overlay.

## Impact

- Host only; no firmware or wire protocol changes.
- New pure-Python module `host/stm32spectrum/spectrum_project.py` plus GUI
  integration in `spectrum_window.py` and `spectrum_hf_window.py`.
- File menu actions, reference checkbox/curves, project/reference file dialogs,
  validation/error status messages and tests.
- Existing analyzer, export, marker and streaming behavior remains unchanged
  when no project or reference is loaded.
