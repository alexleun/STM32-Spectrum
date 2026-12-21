# Proposal

## Why

Logging works (CSV and triggered capture), but operators have no program to
analyze logged captures offline and no compact format for long sessions. The
`.daq` format was visible as a disabled/planned ribbon option. This change
delivers binary `.daq` logging and an offline viewer that opens both existing
CSV sessions and new `.daq` sessions.

## What Changes

- Add `daqfile.py`: a compact, lossless, crash-tolerant `.daq` format with
  self-describing block records (raw u16 frame-major logged channels + optional
  DIO, frame range for triggered slices), event records and anchor records.
- Add `DaqSink` to the recorder, enable `capture_format = csv|daq` in config,
  GUI Format selector, CLI (`daq capture --format daq`) and session/triggered
  capture paths; keep CSV output unchanged.
- Add the capture viewer window (`gui/viewer.py`):
  - offline analysis of CSV and `.daq` session folders or direct data files;
  - summary, channel visibility/value table, event list/markers, wall-clock
    time axis, cursor datetime, time-window navigation (Start/Window/Load/Prev/
    Next/Fit) and optional legend;
  - indexed window loading for `.daq` so long logs stay navigable.
- Expose the viewer via `daq view`, `daq-viewer`, `STM32-DAQ-Viewer.exe`
  packaging, and **File -> Open capture in viewer...** in the main window.
- Add tests for binary format, crash tolerance, triggered `.daq`, format
  selection, GUI `.daq` recording, viewer CSV/`.daq` loading and navigation.
- Update `docs/CAPTURE_VIEWER.md`, `docs/HOST_APP.md`, `docs/TRIGGER_CAPTURE.md`,
  `docs/ROADMAP.md`, README and packaging README. Prior OpenSpec changes are
  already archived; this change becomes a new archived change with synced specs.

## Impact

- Host core (`daqfile.py`, `recorder.py`, `session.py`, `cli.py`) and GUI
  (`main_window.py`, `viewer.py`) plus packaging/docs/tests. No firmware or
  Protocol v6 changes; CSV columns/meta schema remain compatible.
