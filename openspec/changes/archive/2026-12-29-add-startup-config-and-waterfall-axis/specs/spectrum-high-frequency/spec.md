# Spec Delta

## ADDED Requirements

### Requirement: HF startup project/config loading

The HF GUI and `stm32-spectrum hf` launcher SHALL accept `--config PATH`
(alias `--project PATH`) to load a saved HF `*.spectrum-project.json` at
startup before showing the window. An explicit `--board` SHALL override the
project board. Missing, malformed or wrong-GUI files SHALL show an error dialog
and exit non-zero without retaining the window or data-port PID lock.

#### Scenario: Launch HF GUI with a saved project

- **WHEN** the operator launches the HF GUI with `--config PATH` (or `--project PATH`) pointing to a valid HF project
- **THEN** the window opens with the project's profile, analyzer, display, range, trace, marker, waterfall and compensation settings applied
- **AND** an explicitly supplied `--board` overrides the board address stored in the project

#### Scenario: Invalid or missing HF startup config

- **WHEN** the operator launches the HF GUI with a config path that does not exist, is malformed or belongs to the production GUI
- **THEN** an error dialog reports the failure and the process exits non-zero
- **AND** no GUI window remains open and the data-port PID lock is released

### Requirement: HF waterfall history axis while filling

While the configured waterfall history window is still filling, the HF GUI
SHALL size the waterfall history axis and image to the elapsed span of logged
CH0 timestamped rows instead of the full configured duration, and SHALL show
the full configured duration once the logged span reaches it.

#### Scenario: HF waterfall axis grows while filling

- **WHEN** history is configured to 3600 s and ingested timestamped CH0 rows span only 45 s
- **THEN** the waterfall Y range spans -45..0 s with matching image height
- **AND** once the logged rows span at least 3600 s the Y range spans -3600..0 s
