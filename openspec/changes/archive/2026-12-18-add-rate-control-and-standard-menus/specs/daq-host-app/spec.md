# Spec Delta

## ADDED Requirements

### Requirement: Sampling-rate selection is available in the main window

The main window SHALL expose a Rate selector for the active board with the
firmware presets `10000`, `5000`, `2000` and `1000` Hz, labeled with their
sample intervals. Changing it SHALL send the existing `RATE <hz>` control
command and keep the displayed selection synchronized with board status and
console changes.

#### Scenario: Change the sampling rate from the window

- **WHEN** a stopped standalone or master board is connected and the operator selects a different Rate preset
- **THEN** the host sends `RATE <hz>` for the active board and the board/simulator updates its rate and sample intervals
- **AND** the selected value matches the board status and console `rate` commands
- **AND** the status bar and capture metadata report the active rate

#### Scenario: Rate control refuses unsafe changes

- **WHEN** the board is streaming, recording, has an active trigger capture, or is a shared-clock slave
- **THEN** the Rate selector is disabled with an explanatory tooltip
- **AND** a programmatic or console rate change while streaming is refused with a clear error and the selection is restored
- **AND** stopping the stream re-enables rate changes

### Requirement: Standard File Exit and Help menus are available

The main window SHALL provide a File menu with an Exit action that runs the
normal disconnect-all cleanup before closing, and a Help menu with Help and
About actions. Exit SHALL be reachable with Ctrl+Q and Help with F1.

#### Scenario: Exit disconnects all boards cleanly

- **WHEN** one or more boards are connected and the operator triggers File -> Exit
- **THEN** active trigger captures are aborted, recordings stopped, streams stopped, clients closed and the simulator stopped before the window closes
- **AND** settings are saved through the existing close path

#### Scenario: Help and About open informative dialogs

- **WHEN** the operator chooses Help or About from the Help menu
- **THEN** a Help dialog shows quick-start, sampling-rate, capture, console and exit guidance including Ctrl+Q
- **AND** an About dialog shows the application version, protocol/host stack summary and MIT license
