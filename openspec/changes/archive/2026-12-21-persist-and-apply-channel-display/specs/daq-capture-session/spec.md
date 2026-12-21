# Spec Delta

## ADDED Requirements

### Requirement: Session metadata records effective display names and calculations

`meta.json` SHALL store additive per-channel display metadata for every
channel: `display_name` (user label or canonical name), `format` (effective
linear scale, offset, unit, decimals) and `format_source` (`override` or
`default`). Raw CSV/`.daq` samples and canonical CSV column names SHALL remain
unchanged, and existing metadata fields SHALL stay compatible.

#### Scenario: User display settings are saved with the capture

- **WHEN** a GUI session starts after the operator renamed a channel and set a linear scaling override
- **THEN** the matching `meta.json` channel entry records the user `display_name`, the override `format`, and `format_source: override`
- **AND** unmodified channels record their canonical `display_name`, board-default `format`, and `format_source: default`
- **AND** normal, console-started and triggered captures use the same session display metadata

#### Scenario: Raw data stays portable

- **WHEN** a labelled/scaled channel is recorded to CSV or `.daq`
- **THEN** the CSV header and `.daq` channel mapping still use canonical names (`A0`-`A14`, `VREF`, `TEMP`)
- **AND** stored samples remain raw integer counts; older readers that ignore the additive fields keep working

#### Scenario: Legacy metadata remains valid

- **WHEN** a capture without `display_name` or `format` fields is opened
- **THEN** tools fall back to the canonical channel name and the board descriptor's default conversion
