# Tasks

## 1. Wall-clock anchor and axis

- [x] 1.1 Capture host receipt wall time on each `SampleBlock` and anchor each board's trend when its first block arrives; keep Overlay anchor synced to active board (fallback first anchored) and clear on disconnect

  Done: added `SampleBlock.received_at` in `client._rx_loop()`, `BoardSession.wall_anchor` and `_sync_wall_anchor()` in `MainWindow`, clearing on disconnect; tests check `received_at` and live demo anchors.

- [x] 1.2 Add `WallClockAxis` with sparse local `HH:MM:SS` tick labels, date prefix across midnight, fractional labels under 1 s zoom and relative-seconds fallback; use it for trend panes and Overlay; align overlaid curves by board anchors; add `set_wall_anchor`/`Local time` label and full datetime cursor readout

  Done: implemented `WallClockAxis`, `format_wall_timestamp()`, trend/overlay anchoring and overlay x offsets; docs updated.

## 2. Tests, docs and verification

- [x] 2.1 Add tests for axis formatting (normal/fractional/midnight/fallback), trend axis label and cursor datetime, live board anchor, client `received_at`, and overlay wall-clock curve alignment; update docs and Help dialog; run full host pytest

  Done: added tests in `test_gui_trend.py`, `test_gui_window.py`, `test_gui_views.py`, `test_client.py`; updated `docs/HOST_APP.md`, Help dialog and packaging docs. Full host suite passed **219 tests**; no firmware/protocol/CSV/meta changes.
