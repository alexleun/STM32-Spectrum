# Tasks

## 1. Sampling-rate control

- [x] 1.1 Add toolbar **Rate** combo with 10000/5000/2000/1000 Hz labels showing sample time (0.1/0.2/0.5/1 ms); keep `DeviceInfo.rate_hz` and active board state in sync after GUI/console/status updates

  Done: added `rate_combo` in `MainWindow`, `BoardSession.rate_hz`, status-poll sync, and `DaqClient.set_rate()` `DeviceInfo.rate_hz` update.

- [x] 1.2 Wire combo changes through the shared interpreter `rate <hz>` command; disable with explanatory tooltip while streaming/recording/trigger-busy or on a slave clock, reject changes locally with clear error and restore selection on refusal

  Done: `_rate_changed()` and `_sync_rate_control()` implement validation, disabled states, error messages, selection restoration and active-board sync.

## 2. Standard window menus, tests and docs

- [x] 2.1 Add **File ??Exit** (`Ctrl+Q`) using the normal safe disconnect/close path, plus **Help ??Help** (`F1`) and **Help ??About STM32-DAQ** dialogs

  Done: added File/Help menus, `act_exit` bound to `close()` with Ctrl+Q, `show_help()`/`show_about()` using `QMessageBox`, and quick-help/about text with version/license.

- [x] 2.2 Add GUI tests for rate combo presets, direct board rate change, refusal/disabled state while streaming, console selection sync, standard menus/Help/About dialogs and Exit cleanup; update docs and run full host pytest

  Done: added tests in `test_gui_window.py` and `test_client.py`; updated `docs/HOST_APP.md` and packaging quick start. Full host suite passed **216 tests**; no firmware/protocol/CSV/meta changes.

