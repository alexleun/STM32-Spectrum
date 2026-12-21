# Tasks

## 1. Config and legend visibility

- [x] 1.1 Add `show_legend: bool = False` to `AppConfig` with load normalization and round-trip persistence; add config tests for default/round-trip/invalid value

  Done: added field and validation in `gui/config.py`; `test_gui_config.py` covers default false, true round-trip and non-bool fallback.

- [x] 1.2 Add compact legend creation plus `set_show_legend()`/`legend_visible` to `TrendWidget` and `OverlayView`; preserve visibility across configure/rebuild and propagate via `BoardViewArea.set_show_legend()` including panes added after the toggle

  Done: legends use 8pt labels/tighter spacing, visibility is stored and applied in `_add_legend`/configure/rebuild; `BoardViewArea` forwards to panes and overlay and applies stored flag to new boards.

## 2. View menu action, tests and docs

- [x] 2.1 Add checkable **View -> Show legend** action in `MainWindow`, initialized from config, opening/closing all legends and persisting `config.show_legend`

  Done: `act_legend` toggles `_set_show_legend()`, which updates config and `view_area`; `save_settings()` persists via config.

- [x] 2.2 Add GUI test covering hide/show across trend panes and overlay plus persistence; update `docs/HOST_APP.md`; run full host pytest

  Done: `test_gui_views.py` verifies default hidden, legend visibility on trend/overlay before and after toggles, and `show_legend=True` persisted on close. Full host suite passed **214 tests**; `docs/HOST_APP.md` documents the View menu toggle. No firmware/protocol/CSV/meta changes.
