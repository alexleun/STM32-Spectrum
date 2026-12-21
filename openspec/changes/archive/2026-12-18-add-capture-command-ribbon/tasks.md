# Tasks

## 1. Recorder format and config persistence

- [x] 1.1 Extend `AppConfig` with `capture_format: str = "csv"` and `trigger_config: dict = field(default_factory=dict)`; add `TriggerConfig.from_dict()` with safe validation; make settings round-trip both fields while preserving existing config fields

  Done: added `capture_format`/`trigger_config` to `AppConfig`, normalized unsupported formats to `csv` and non-dict trigger config to `{}` on load; `TriggerConfig.from_dict()` validates/filters fields; config tests cover round-trip, invalid format fallback and bad trigger config.

- [x] 1.2 Add `CAPTURE_FORMATS = ("csv",)` / `make_sink()` in `recorder.py` and `Session(capture_format="csv")`/`set_capture_format()` validation; keep `CsvSink` output unchanged and reject unsupported formats (e.g. `"daq"`) with a clear error; add CLI `--format csv` option wired to Session

  Done: added `validate_capture_format()`, `CAPTURE_FORMATS`/`make_sink()` and `Session(capture_format=..., set_capture_format())`; unsupported `daq` raises a clear error without creating a folder; CSV sinks unchanged; `daq capture --format {csv,daq}` wired to continuous/triggered sessions; tests cover CSV-only sink selection, Session validation, and CLI rejection of `--format daq`.

## 2. Capture ribbon and direct actions

- [x] 2.1 Add `host/stm32daq/gui/ribbon.py` with small painted icons (record, stop, play, pause, trigger, setup, folder, marker, scan, connect, disconnect, demo); add icons to main toolbar actions and a non-movable Capture ribbon toolbar with Capture group (Record/Stop REC, Marker, Arm/Cancel Trigger, Trigger Setup) and Output group (Save Folder, Format combo CSV active / .daq disabled coming later, folder label/tooltip)

  Done: added painted `make_icon()` icons and a second non-movable icon-under-text Capture ribbon; main toolbar actions also have icons; Output group shows Save Folder, Format combo (CSV beta active, .daq coming soon disabled) and folder label. `test_gui_ribbon.py` checks ribbon style, icons, action labels and combo state.

- [x] 2.2 Implement direct Record/Stop REC (`_record_clicked` toggles recording without dialog; keep `Record options...` via existing dialog in Tools menu), direct Trigger Arm/Cancel (`act_trigger` uses current interpreter trigger config/logged channels without opening the dialog; disabled when disconnected/recording), persist trigger config on changes/arm and load it on connect with validation fallback, and keep button text/icons/tooltips in sync with state

  Done: ribbon Record toggles continuous recording directly with no dialog and Tools → Record options keeps the detail dialog; ribbon Arm Trigger/Cancel Trigger runs via shared interpreter/core without opening a dialog, updates icon/text/tooltip/state, persists `trigger_config` on config change/arm/save, and reloads it safely on connect with fallback. Tests cover one-click Record/Stop (dialog forbidden), direct DIO trigger complete/cancel, persisted config reload, and button state.

## 3. Save folder selection and format UI

- [x] 3.1 Implement Output folder display/selection: default `Documents\STM32-DAQ\captures` shown when `capture_root` empty; Save Folder action opens directory picker; `set_capture_folder()` updates config and all board sessions, saves config, restores default on empty/None; update folder label/tooltip

  Done: added `_choose_capture_folder()` using `QFileDialog.getExistingDirectory`, `set_capture_folder()` updates config/board sessions/label/tooltip and saves config, and `Use default capture folder` restores the default; tests verify label/path persistence and active-recording folder stability.

- [x] 3.2 Implement Format combo/state: show CSV active and `.daq (coming later)` disabled; persist `capture_format`; reject unsupported values; update board sessions; ensure folder/format changes never alter an active recording's existing session and remain compatible with CSV/meta/events outputs

  Done: Format combo CSV active / .daq item disabled; `_capture_format_changed()` validates via recorder, persists config, updates board sessions, and rejects unsupported values (testing programmatic `daq` attempt leaves csv and logs error); active recording keeps its session/folder when folder/format changes; CSV output unchanged.

## 4. Tests, docs and verification

- [x] 4.1 Add config/recorder/session/CLI tests for format validation (`csv` works, `daq` rejected cleanly, CSV output unchanged), trigger config round-trip/from_dict validation, and capture folder persistence/default behavior

  Done: added config round-trip/fallback tests (`test_gui_config.py`), recorder format tests (`test_recorder.py`), Session format validation test (`test_trigger.py`), CLI `--format daq` rejection test (`test_trigger_cli.py`), and ribbon folder/default tests (`test_gui_ribbon.py`).

- [x] 4.2 Add offscreen GUI tests for ribbon icons/actions, one-click Record/Stop without dialog, one-click Trigger Arm/Cancel without opening dialog, persisted trigger settings reload, Save Folder update/default, format combo CSV active/daq disabled, and existing GUI suites unchanged; run full host pytest and OpenSpec strict validation

  Done: added `host/tests/test_gui_ribbon.py` (5 tests) covering all requested UI behaviors; full host suite **212 passed**; `openspec validate add-capture-command-ribbon --strict` and `--specs --strict` (8 specs) passed. Test fixtures that used port 5001 were moved to unique ports so tests can run while a separate GUI process owns 5001.

- [x] 4.3 Update `docs/HOST_APP.md`, `docs/TRIGGER_CAPTURE.md`, README/doc references for the capture command ribbon, direct actions, save folder and format choice (CSV beta; .daq planned); run quickstart/basic smoke if touched; record verification notes and archive the change with synced specs

  Done: updated `HOST_APP.md` (window/ribbon/control table, triggered capture primary workflow, recording direct/options, capture location default/custom folder/format, CLI `--format`), `TRIGGER_CAPTURE.md` (ribbon quick start, check-it-works workflow), and archived `add-capture-command-ribbon` with `daq-host-app` and `daq-capture-session` specs synced. Verification: 212 host tests, strict spec validation, no firmware/Protocol/CSV-schema changes.
