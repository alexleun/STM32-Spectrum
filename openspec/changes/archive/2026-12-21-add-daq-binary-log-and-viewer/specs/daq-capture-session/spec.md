# Spec Delta

## RENAMED Requirements

- FROM: `### Requirement: Capture format is selectable with CSV as the beta sink`
- TO: `### Requirement: Capture format is selectable with CSV or .daq`

## MODIFIED Requirements

### Requirement: Capture format is selectable with CSV or .daq

The recorder/session/config layer SHALL support `csv` and `daq` capture formats. CSV output SHALL remain unchanged; `.daq` sessions SHALL write `data.daq` plus `meta.json` and `events.log`; unsupported format names SHALL be rejected clearly without silently writing another format.

#### Scenario: CSV capture remains unchanged

- **WHEN** a session is started with the default/csv format
- **THEN** it writes `data.csv`, `meta.json` and `events.log` exactly as before
- **AND** normal and triggered captures keep existing folder/column/metadata rules

#### Scenario: Planned .daq format is refused cleanly

- **WHEN** session or CLI code requests an unsupported format such as `parquet`
- **THEN** a clear error is raised/returned and no misleading session folder is created

#### Scenario: Format setting round-trips

- **WHEN** the window closes/reopens or config is loaded
- **THEN** `capture_format` restores when `csv`/`daq` and defaults to `csv` when missing/invalid

## ADDED Requirements

### Requirement: Binary .daq sessions are compact, lossless and crash-tolerant

The `.daq` record stream SHALL store length-prefixed records: a versioned file header, block records with frame-major u16 logged analog values and optional DIO, event records and anchor records. Readers SHALL ignore at most one truncated tail record and keep complete records.

#### Scenario: Lossless block and slice round-trip

- **WHEN** a `.daq` block is written with selected channel indices, sync_tick, DIO and a frame range
- **THEN** reading the record yields the exact selected u16 values, DIO words, sequence, timing/rate fields and frame range metadata
- **AND** events and anchor records are readable in order

#### Scenario: .daq format is selected

- **WHEN** session, CLI (`daq capture --format daq`) or the GUI Format selector requests `daq`
- **THEN** the session writes `data.daq`, `meta.json` and `events.log` (no `data.csv`)
- **AND** `meta.json` records `format: daq` and the logged channel descriptor
- **AND** triggered captures write the same pre/post frame slices with exact frame indices and DIO words

#### Scenario: Crash leaves readable records

- **WHEN** a writer exits without closing the session
- **THEN** the `.daq` file still opens and iterates complete records
- **AND** `meta.json` remains at its last written status (for example `recording`)
