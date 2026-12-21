# Tasks

## 1. Session metadata and GUI sync

- [x] 1.1 Add `Session.set_channel_display()` and additive `display_name`/`format`/`format_source` metadata per channel using effective user names/formats or board defaults; keep raw CSV/`.daq` values and canonical names unchanged

  Done: `session.py` builds channel entries with display metadata; CSV/.daq sinks unchanged; metadata remains backward compatible.

- [x] 1.2 Sync session display names/formats on connect, channel rename and scaling edits so normal, console and triggered captures save them

  Done: `MainWindow._sync_session_channel_display()` called in `connect_to`, `_rename_channel` and `_open_scaling`; same Session is used by trigger engine/interpreter.

## 2. Viewer application, tests and docs

- [x] 2.1 Apply saved display names and linear calculations in viewer plot/table/cursor; add Raw counts toggle and fallback for older captures; update y-axis/units/legend

  Done: `gui/viewer.py` builds `display_names`/`formats`, applies conversions in `_draw_channel`/`_value_text`, adds `Raw counts` checkbox, mixed-unit y label and canonical tooltip; fallback from descriptor defaults.

- [x] 2.2 Add tests for saved metadata and viewer round-trip (normal capture, alias/scale applied, raw toggle, legacy fallback); update docs and OpenSpec; run full host pytest

  Done: extended `test_gui_viewer.py`; updated `docs/HOST_APP.md`, `docs/CAPTURE_VIEWER.md`, `docs/ROADMAP.md`; full host suite passed **231 tests**; specs synced.
