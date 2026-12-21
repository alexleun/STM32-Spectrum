# Spec Delta

## ADDED Requirements

### Requirement: Capture command ribbon exposes icon actions and direct controls

The main window SHALL provide an Office-style capture command ribbon with icon
actions usable directly without opening a dialog: Record/Stop REC, Arm/Cancel
Trigger using the current persisted trigger settings for the active board,
Trigger Setup, Save Folder and Format. Direct actions SHALL be disabled without
a board and SHALL respect recording/trigger mutual exclusion.

#### Scenario: Direct Record from the ribbon

- **WHEN** a board is connected, streaming is idle or active, and no trigger is active, and the operator clicks Record on the ribbon
- **THEN** a normal continuous recording starts without opening a dialog
- **AND** clicking the same button while recording stops it
- **AND** the button text/icon/state reflect Record versus Stop REC

#### Scenario: Direct Arm Trigger from the ribbon

- **WHEN** the operator has configured a trigger once and clicks Arm Trigger on the ribbon for the connected active board
- **THEN** the trigger arms using the current trigger settings and logged channels without opening a dialog
- **AND** the button becomes Cancel Trigger while the trigger is active
- **AND** clicking it while active cancels/aborts the trigger according to the existing incomplete-capture semantics

#### Scenario: Trigger settings persist across sessions

- **WHEN** the operator changes/arms a valid trigger configuration and closes/reopens the window or reconnects to the same type of board
- **THEN** the persisted trigger configuration is loaded and displayed in the Trigger Setup dialog and used by the ribbon Arm Trigger action
- **AND** an invalid saved configuration falls back safely without crashing the window

#### Scenario: Recording and trigger actions do not overlap

- **WHEN** a normal recording is active
- **THEN** the Arm Trigger ribbon action is unavailable/refused with a clear error
- **AND** when a trigger capture is active, Record is unavailable/refused

### Requirement: Capture folder and format are selectable and persistent

The Capture ribbon Output group SHALL display the current capture folder
(default `Documents\STM32-DAQ\captures`), let the operator choose another folder,
and persist the folder and format settings. It SHALL show CSV active and `.daq`
disabled/coming later, reject unsupported formats cleanly, and apply chosen
folder/format to new captures without changing an active session.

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
- **THEN** `CSV` is available and selected by default while `.daq` is visibly disabled/coming later
- **AND** the persisted `capture_format` remains a supported format and CSV sessions contain the same columns/metadata as before
- **AND** requesting an unsupported format such as `daq` raises a clear error rather than silently writing a different format
