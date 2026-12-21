# Proposal

## Why

Triggered capture currently relies on opening a modeless configuration dialog
and clicking Arm there every time; a dialog that looks like a message box is
hard to use for a repeated bench action. The main window already has toolbar
actions but no icon-driven capture command bar, no visible/settable capture
folder, and no capture-format selection. Operators want an Office-style command
bar where configured capture actions can be run with one click, output location
is visible and configurable, and the format can later grow beyond CSV.

## What Changes

- Add an Office-style **Capture ribbon/command bar** with icon actions:
  - direct **Record/Stop REC** toggle (normal recording starts without a modal
    dialog; record details remain available as an optional dialog),
  - direct **Arm Trigger / Cancel Trigger** toggle using the current persisted
    trigger configuration, plus an optional **Trigger Setup** action for editing
    settings,
  - **Marker** action and stream/board actions with icons in the main toolbar.
- Persist the configured trigger settings in `AppConfig` so the ribbon's
  Arm/Cancel button can run repeatedly after configuring once (targeting the
  active board at click time).
- Add an **Output** group to the ribbon:
  - a **Save Folder** picker button showing the current/default capture folder
    (default remains `Documents\STM32-DAQ\captures`) and persisting the selected
    `capture_root`; existing board sessions update to the new folder for future
    captures,
  - a **Format** selector showing `CSV` (active in this beta) and `.daq`
    (disabled/coming later) with persisted `capture_format`; the recorder sink
    interface accepts only CSV for now and rejects unsupported formats with a
    clear error rather than silently falling back.
- Add tests for ribbon actions/icons, direct trigger arm/cancel without opening
  the dialog, persisted trigger settings, capture folder selection/default,
  format selector/session validation, and unchanged CSV/meta/events output.
- Update user documentation for the ribbon workflow, save folder and format
  choice.

Out of scope: implementing the `.daq` binary recorder in this beta version,
Protocol v6/firmware changes, CSV/meta/events schema changes, and the existing
trigger evaluation semantics.
