# Spec Delta

## MODIFIED Requirements

### Requirement: Offline capture viewer analyzes CSV and .daq sessions

The host application SHALL provide an offline viewer for logged CSV and `.daq` session folders/files. It SHALL show session summary, channel visibility and cursor values, event markers/navigation, a local wall-clock time axis, time-window navigation and optional legend.

#### Scenario: Open and analyze a .daq or CSV capture

- **WHEN** the operator opens a capture via `daq view`, `daq-viewer`, `STM32-DAQ-Viewer.exe`, **File -> Open capture in viewer...**, or File -> Open in the viewer
- **THEN** the viewer loads `meta.json`/`events.log` and plots selected channels for the requested time window
- **AND** the bottom axis uses local wall-clock time and the cursor readout shows full date/time with saved calculated values by default (or raw counts when Raw counts is enabled)
- **AND** the channel table allows hiding/showing channels and the event list jumps to an event time
- **AND** Start/Window/Load/Prev/Next/Fit controls navigate long captures without loading the whole `.daq` file at once
- **AND** an invalid path reports an error without crashing

## ADDED Requirements

### Requirement: Capture viewer applies saved channel names and calculations

The capture viewer SHALL show saved `display_name` labels and apply the saved
linear `format` calculation by default for plots, channel table units/cursor
values and legend entries. A **Raw counts** toggle SHALL show raw ADC counts and
units instead; captures without display metadata SHALL fall back to canonical
names and board defaults.

#### Scenario: Saved names and engineering units are visible

- **WHEN** a capture with `display_name` and `format` metadata is opened
- **THEN** the channel table and legend show the user display name (canonical name in tooltip)
- **AND** plotted values use `raw * scale + offset`, the unit column shows the saved unit and the cursor shows formatted values with the saved decimals
- **AND** the y-axis names the common unit, indicates mixed units, or reads `counts` in raw mode

#### Scenario: Raw counts toggle restores raw analysis

- **WHEN** the operator enables **Raw counts**
- **THEN** curves plot raw ADC values and the unit column/cursor values show raw counts
- **AND** disabling it restores the saved calculated display
