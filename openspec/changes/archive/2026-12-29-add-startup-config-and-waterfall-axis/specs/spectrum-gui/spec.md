# Spec Delta

## ADDED Requirements

### Requirement: Startup project/config loading

The production GUI and its `stm32-spectrum spectrum` launcher SHALL accept
`--config PATH` (alias `--project PATH`) to load a saved
`*.spectrum-project.json` at startup before the window is shown, restoring
connection, analyzer, display, trace, marker and compensation settings. An
explicit `--board` SHALL override the project board. A missing, malformed or
wrong-GUI config file SHALL show an error dialog and exit non-zero without
leaving a window open or retaining the data-port PID lock.

#### Scenario: Launch with a saved project

- **WHEN** the operator launches the production GUI with `--config PATH` (or `--project PATH`) pointing to a valid production project
- **THEN** the window opens with the project's analyzer, display, range, trace, marker, waterfall and compensation settings applied
- **AND** an explicitly supplied `--board` overrides the board address stored in the project

#### Scenario: Invalid or missing startup config

- **WHEN** the operator launches the GUI with a config path that does not exist, is malformed or belongs to the HF GUI
- **THEN** an error dialog reports the failure and the process exits non-zero
- **AND** no GUI window remains open and the data-port PID lock is released

### Requirement: Waterfall history axis while filling

While the configured waterfall history window is still filling, the production
GUI SHALL size the waterfall history axis and image to the elapsed span of
logged timestamped rows instead of the full configured duration. An empty or
single-row history SHALL keep the full configured window, and the full
configured duration SHALL appear once the logged span reaches it.

#### Scenario: History axis grows while filling

- **WHEN** history is configured to 3600 s and ingested timestamped rows span only 30 s
- **THEN** the waterfall Y range spans -30..0 s with matching image height
- **AND** the absolute clock labels at the top and bottom are the latest and earliest row timestamps

#### Scenario: Empty or single-row history keeps full window

- **WHEN** history is configured to 3600 s and no rows or only one row exist
- **THEN** the waterfall Y range spans -3600..0 s

#### Scenario: Full history restores configured window

- **WHEN** history is configured to 3600 s and ingested rows span at least 3600 s
- **THEN** the waterfall Y range spans -3600..0 s
