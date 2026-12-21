# Tasks

## 1. Binary `.daq` format and recording

- [x] 1.1 Add `daqfile.py` writer/reader/index with block, event and anchor records, DIO/tick flags, frame slices and truncated-tail tolerance

  Done: `DaqFileWriter`, `scan_daq`, `iter_block_payloads`, `decode_block_frames`, `iter_blocks`; standard-library only.

- [x] 1.2 Add `DaqSink`, enable `CAPTURE_FORMATS = ("csv", "daq")`, `make_sink("daq")`, Session validation and CLI `--format daq`; keep CSV output unchanged and add `daq` metadata descriptors

  Done: `recorder.py` DaqSink writes `data.daq`/`meta.json`/`events.log`; Session/CLI accept `daq`; triggered slices write exact `first_frame`/`frame_count`/DIO; GUI Format combo exposes `.daq (binary)` and persists it.

## 2. Capture viewer

- [x] 2.1 Add GUI capture viewer window (`gui/viewer.py`): open CSV/.daq folders or direct data files, summary, channel visibility/cursor value table, event list/markers, wall-clock axis, time-window controls, Fit, legend toggle, About/Exit

  Done: implemented `CaptureDocument`, `open_capture`, `ViewerWindow`, `run`/`main`; `.daq` uses indexed window loading, CSV loaded once and range-filtered.

- [x] 2.2 Add launch paths: `daq view [path]`, `daq-viewer` script, `STM32-DAQ-Viewer.exe` packaging spec/entry and **File -> Open capture in viewer...** in main window

  Done: updated `cli.py`, `pyproject.toml`, `packaging/viewer_entry.py`, `viewer.spec`, `packaging/build.py`, `gui/main_window.py` File action and packaging README.

## 3. Tests, docs, roadmap and OpenSpec

- [x] 3.1 Add tests for binary round-trip/slices/crash tolerance, DaqSink layout/meta, CLI `.daq` capture/trigger, GUI format switch/.daq recording, viewer load/navigation/CSV/direct path/CLI smoke; update old CSV-only tests; run full host pytest

  Done: added `test_daqfile.py` and `test_gui_viewer.py`, extended recorder/trigger/session/config/ribbon/CLI tests; full host suite passed **229 tests**; docs, roadmap and OpenSpec updated.

- [x] 3.2 Update `docs/CAPTURE_VIEWER.md`, `docs/HOST_APP.md`, `docs/TRIGGER_CAPTURE.md`, `docs/ROADMAP.md`, README and packaging README; sync/archive this OpenSpec change

  Done: docs and roadmap reflect completed `.daq` logging/viewer and remaining database/Parquet/DIO backlog; change validated strict and archived with specs synced.
