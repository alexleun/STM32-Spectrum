# Proposal

## Why

Operators configure display channel names and per-channel scale/offset/unit
conversions in the live window, but those settings lived only in the GUI config.
Recorded sessions kept raw canonical descriptors and the offline viewer ignored
user names and calculations. Analysis of a capture on another machine or later
therefore lost the operator's channel meaning and engineering units.

## What Changes

- Store additive display metadata per channel in `meta.json` (`display_name`,
  `format` with scale/offset/unit/decimals and `format_source`) using the
  effective GUI names/overrides or the board default descriptor.
- Keep CSV columns, `.daq` payloads and raw ADC values canonical/raw; all
  existing metadata fields remain compatible.
- Apply saved display names and linear calculations in the capture viewer for
  plot conversion, channel table labels/units and cursor values.
- Add a **Raw counts** checkbox in the viewer to switch back to raw ADC counts
  and numbers; older captures without display metadata fall back to canonical
  names and board descriptor defaults.
- Sync the session display configuration when connecting, renaming channels or
  editing scaling so normal, console and triggered captures all save it.
- Update tests, docs and OpenSpec specs.

## Impact

- Host only: `session.py`, `gui/main_window.py`, `gui/viewer.py`, tests/docs.
- No firmware, protocol, CSV column or raw sample changes.
