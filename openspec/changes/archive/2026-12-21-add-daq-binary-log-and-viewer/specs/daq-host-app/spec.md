# Spec Delta

## MODIFIED Requirements

### Requirement: Capture folder and format are selectable and persistent

The Capture ribbon Output group SHALL display the current capture folder (default `Documents\STM32-DAQ\captures`), let the operator choose another folder, and persist folder and format settings. It SHALL offer `CSV (beta)` and `.daq (binary)`, reject unsupported formats, and apply chosen folder/format to new captures without changing an active session.

#### Scenario: Choose a capture folder

- **WHEN** the operator chooses a folder in Save Folder
- **THEN** the ribbon label/tooltip and `config.capture_root` reflect that folder
- **AND** new recordings/triggered captures on connected boards use it
- **AND** an already-open recording keeps its existing folder

#### Scenario: Default capture folder

- **WHEN** no custom capture folder is configured (or the operator restores the default)
- **THEN** captures use `Documents\STM32-DAQ\captures`
- **AND** the ribbon displays/identifies that default path

#### Scenario: Format selection in beta

- **WHEN** the operator opens the Format selector
- **THEN** `CSV (beta)` and `.daq (binary)` are both available and stored in `capture_format`
- **AND** new sessions use the selected format while an active session keeps its format
- **AND** requesting an unsupported format raises a clear error rather than silently writing another format

## ADDED Requirements

### Requirement: Offline capture viewer analyzes CSV and .daq sessions

The host application SHALL provide an offline viewer for logged CSV and `.daq` session folders/files. It SHALL show session summary, channel visibility and cursor values, event markers/navigation, a local wall-clock time axis, time-window navigation and optional legend.

#### Scenario: Open and analyze a .daq or CSV capture

- **WHEN** the operator opens a capture via `daq view`, `daq-viewer`, `STM32-DAQ-Viewer.exe`, **File -> Open capture in viewer...**, or File -> Open in the viewer
- **THEN** the viewer loads `meta.json`/`events.log` and plots selected channels for the requested time window
- **AND** the bottom axis uses local wall-clock time and the cursor readout shows full date/time and raw sample values
- **AND** the channel table allows hiding/showing channels and the event list jumps to an event time
- **AND** Start/Window/Load/Prev/Next/Fit controls navigate long captures without loading the whole `.daq` file at once
- **AND** an invalid path reports an error without crashing
