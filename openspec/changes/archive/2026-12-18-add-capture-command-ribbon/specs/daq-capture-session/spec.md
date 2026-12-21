# Spec Delta

## ADDED Requirements

### Requirement: Capture format is selectable with CSV as the beta sink

The recorder/session layer SHALL accept a capture format selection with `csv`
as the supported beta format. Unsupported formats, including the planned
`.daq` format, SHALL be rejected with a clear error and SHALL NOT silently write
CSV or alter existing CSV columns, `meta.json` fields or `events.log` format.
The configuration and GUI SHALL persist the selected format and expose `.daq`
as a disabled/planned option until implemented.

#### Scenario: CSV capture remains unchanged

- **WHEN** a session is started with the default/csv format
- **THEN** it writes `data.csv`, `meta.json` and `events.log` exactly as before
- **AND** normal and triggered captures continue to use the existing folder/column/metadata rules

#### Scenario: Planned .daq format is refused cleanly

- **WHEN** session or CLI code requests the `daq` format in this beta
- **THEN** a clear unsupported-format error is raised/returned
- **AND** no partial/misleading session folder is created as if it were a valid binary capture

#### Scenario: Format setting round-trips

- **WHEN** the window closes/reopens or the configuration is loaded
- **THEN** the persisted `capture_format` is restored when supported and defaults to `csv` if invalid/missing
