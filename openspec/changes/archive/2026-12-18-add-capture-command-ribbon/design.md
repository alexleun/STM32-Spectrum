# Design

## Context

The main window uses `QToolBar` actions (`act_scan`, `act_start`, `act_record`,
etc.) with text buttons. Trigger setup lives in `gui/trigger.py`
(`TriggerDialog`) and `Interpreter` owns a draft `TriggerConfig` plus a
`TriggerEngine`. Recording uses `Session`/`Recorder`/`CsvSink`; `AppConfig`
already has `capture_root` (empty means `default_capture_root()`), but no UI or
format field. The trigger dialog should remain available for configuration,
but common operation should be one-click from a command bar.

## Goals / Non-Goals

**Goals:**

- Office-style capture command bar with icons and direct actions.
- One-click trigger arm/cancel using current/persisted trigger configuration;
  one-click Record/Stop.
- Visible, changeable, persisted capture folder; default path remains
  `Documents\STM32-DAQ\captures`.
- Format selector/persistence with CSV active today and `.daq` visibly planned
  but not selectable/supported yet.
- Keep CSV columns, `meta.json` existing fields, trigger semantics and normal
  capture behavior unchanged.

**Non-Goals:**

- Implementing the `.daq` binary format/writer now.
- Changing firmware/Protocol v6 or the trigger evaluation engine.
- Rewriting the whole window into a complex tabs/ribbon framework; a compact
  icon command bar is enough.

## Decisions

### Ribbon/command bar layout

- Keep the main `QToolBar` for Board and Stream commands, add icons and a
  readable tool button style.
- Add a second non-movable `QToolBar` ("Capture") below a toolbar break with
  large `ToolButtonTextUnderIcon` actions and small group labels:
  - **Capture**: `Record/Stop REC` (red record or stop icon), `Marker`,
    `Arm Trigger/Cancel Trigger` (trigger/stop icon), `Trigger Setup`.
  - **Output**: `Save Folder` (folder icon), current folder label/tooltip,
    `Format` combo (`CSV (beta)` active; `.daq (coming soon)` disabled).
- Create simple vector-like `QIcon`s in `gui/ribbon.py` with `QPainter` (no new
  dependencies/assets); action icons remain available to tests via `.icon()`.
- Record button starts a continuous recording directly using `run_name=""`,
  configured operator and empty note; `Record options...` remains in the Tools
  menu for entering run details.

### Direct trigger command and persistence

- `MainWindow` adds `act_trigger` ("Arm Trigger"/"Cancel Trigger"):
  - when the active interpreter's `TriggerEngine.busy` is false, clicking it
    validates/arms the current interpreter trigger config with the active
    board's logged channels (same path as the dialog helper) without opening
    any dialog;
  - when busy, clicking it cancels/aborts the trigger (partial saves become
    incomplete as already specified);
  - it is disabled when no board is connected or a normal recording is active.
- `TriggerConfig.from_dict()` loads a persisted configuration; `AppConfig` gets
  `trigger_config: dict`. On connect/board selection the saved config is applied
  to the interpreter if valid for that board (falling back to defaults if
  invalid/unsupported, e.g. saved DIO config on a legacy board). Every
  successful config change/arm updates `config.trigger_config`, and settings
  are saved with the rest of `AppConfig`.
- Trigger dialog remains for detailed setup (`Trigger Setup` action) and keeps
  persistent errors; clicking Arm Trigger on the bar is the primary workflow.

### Capture folder and format

- Add `AppConfig.capture_format: str = "csv"`. Valid formats are defined by the
  recorder layer (`CAPTURE_FORMATS = ("csv",)`); `.daq` is a UI placeholder
  only in this beta and is disabled in the combo with a "coming later" tooltip.
- `Session` gains `capture_format` (default `"csv"`) with validation and sink
  creation through a recorder helper (`make_sink()`), raising a clear
  `SessionError` for unsupported formats. `CsvSink` remains the only sink and
  its CSV/meta/event output is unchanged. CLI `daq capture` accepts
  `--format csv` (default) for future-proof scripting.
- `MainWindow` Output group shows the resolved capture root. `Save Folder`
  opens `QFileDialog.getExistingDirectory` starting at the current folder; the
  chosen path is persisted in `config.capture_root`, applied to all board
  `Session` instances for future captures, and shown in the label/tooltip.
  `set_capture_folder(None/"")` restores the default folder; existing open
  recordings keep their original session folder.
- Format changes update `config.capture_format` and board sessions; unsupported
  values are refused and the combo stays on CSV. Settings save immediately for
  folder/format changes and on window close for trigger config.

## Risks / Trade-offs

- Two toolbar rows take a little vertical space; action names remain available
  on `MainWindow` so existing tests/workflows still work.
- Loading a persisted trigger config on a different board protocol can fail
  validation; fallback to defaults with no crash is intentional.
- `.daq` is intentionally disabled rather than writing a misleading partial
  format; the sink factory leaves a clean extension point for a future change.
