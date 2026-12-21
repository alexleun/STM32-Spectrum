# daq-capture-session Specification

## Purpose

Defines what a capture on disk is: the session folder, the CSV data file, the
metadata that makes the capture interpretable without the application, and the
lifecycle guarantees that keep a capture usable after a crash.

## Requirements

### Requirement: Session folder

Each recording SHALL create a session folder under the configured capture root
named with the host start time and the board address, and SHALL contain
`data.csv`, `meta.json` and `events.log`. The folder SHALL be created before the
first block is written and SHALL never overwrite an existing session.

#### Scenario: New session

- **WHEN** a recording starts against `192.168.1.51` at 14:05:12 on 2 December
  2026
- **THEN** a folder named with that timestamp and address is created and contains
  the three session files

#### Scenario: Name collision

- **WHEN** a session folder with the same name already exists
- **THEN** a suffix is added and no existing file is overwritten

### Requirement: CSV data file

`data.csv` SHALL contain one header row and one row per sample frame: `time_s`, `sequence`, `frame`, then `tick` for version 5 streams, then one column per **logged** channel in `HELLO` order. `time_s` SHALL be seconds since capture start with millisecond resolution; samples SHALL be raw integer counts; rows SHALL be written only for packets whose checksum is valid. A capture with every channel logged SHALL contain all channel columns; a subset SHALL contain only the selected columns.

#### Scenario: Header follows discovery

- **WHEN** the board reports 17 channels in a known order and all are logged
- **THEN** the CSV header lists those 17 channel names in that order after the fixed columns, plus `tick` for a version 5 stream

#### Scenario: Subset of channels

- **WHEN** only A0 and A2 are logged
- **THEN** the CSV header contains those two channel columns after the fixed columns (and `tick` for a version 5 stream)
- **AND** every data row has two channel values

#### Scenario: Tick maps rows to the shared axis

- **WHEN** two version 5 captures from a master and a slave are read
- **THEN** each row carries the tick that identifies its sample instant
- **AND** adding the board's offset aligns the rows on one axis

#### Scenario: Invalid packet

- **WHEN** a packet fails checksum validation
- **THEN** none of its frames appear in the CSV

### Requirement: Session metadata

`meta.json` SHALL record the `HELLO` identity line and every channel descriptor,
each with a `logged` flag, the CSV column set, protocol version, sample rate,
board address, host adapter address, application version, operator, run note,
start time in ISO 8601 with UTC offset, and the board timestamp anchor. At close
it SHALL also record block count, duration, invalid and dropped counts, and a
completion status.

#### Scenario: Metadata matches the stream

- **WHEN** a session is opened after recording
- **THEN** the metadata lists every channel with its logged flag
- **AND** the `logged` channels match the CSV columns in `HELLO` order

#### Scenario: Logged selection is recorded

- **WHEN** a session logs a subset of the board's channels
- **THEN** `meta.json` records the selected column names
- **AND** the unselected descriptors are present with `logged=false`

#### Scenario: Close finalises metadata

- **WHEN** a recording is stopped normally
- **THEN** the metadata is rewritten with final counts and a completed status

### Requirement: Crash-tolerant lifecycle

The recorder SHALL flush written data at least once per second and SHALL leave
`data.csv` decodable when the process ends without closing. A session whose
metadata still reports a recording status SHALL be identifiable as incomplete.

#### Scenario: Process terminated while recording

- **WHEN** the recorder is killed during a run
- **THEN** the rows already flushed are readable and parse correctly
- **AND** the metadata identifies the session as incomplete

### Requirement: Event log

`events.log` SHALL record the recording start and stop, rate changes, operator
markers and detected sequence gaps, each with its capture-relative time and a text
description.

#### Scenario: Marker is recorded

- **WHEN** the operator adds a marker at 12.500 s
- **THEN** the event log contains a line at that time with the marker text

#### Scenario: Gap is recorded

- **WHEN** the sequence numbers show a gap during recording
- **THEN** the event log records the gap with its capture-relative time

### Requirement: Shared clock metadata

`meta.json` SHALL contain a `clock` object recording the board's role, the master board address, whether the session was armed, the latched tick at start, and the tick offset to the master. A standalone capture SHALL record `role=standalone` with a null offset. The metadata SHALL be sufficient to align the capture with another capture from the same armed session.

#### Scenario: Two aligned captures

- **WHEN** a master and an armed slave record the same session
- **THEN** both `meta.json` files name the same master and carry each board's offset
- **AND** a reader can map a slave row to the master's tick by adding the offset

#### Scenario: Standalone capture

- **WHEN** a board records without a shared clock
- **THEN** `meta.json` reports `role=standalone` and no offset
- **AND** the capture remains valid on its own

### Requirement: Digital samples in capture files

For protocol v6 recordings, each CSV row SHALL include a `DIO` column appended
after the selected analog channel columns. Its value SHALL be the frame's
16-bit DIO word written as four lowercase hexadecimal digits. `meta.json` SHALL
include a `dio` object with `bits=16`, pins `PE0-PE15`, column `DIO` and
encoding `hex4`. Version 4 and 5 recordings SHALL keep their existing columns
and SHALL NOT add a DIO column or `dio` metadata.

#### Scenario: Version 6 CSV header and rows

- **WHEN** a v6 session logs A0 and A2
- **THEN** the CSV header is `time_s, sequence, frame, tick, A0, A2, DIO`
- **AND** each row's `DIO` value matches the corresponding frame's 16-bit DIO word in four hex digits

#### Scenario: Metadata describes the digital column

- **WHEN** a v6 session closes
- **THEN** `meta.json` contains the `dio` object with bits, pins, column and encoding
- **AND** `csv.columns` includes `DIO`

#### Scenario: Digital logging is independent of analog selection

- **WHEN** the operator logs only A0 on a v6 board
- **THEN** the CSV contains A0 and DIO columns

#### Scenario: Legacy v5 capture is unchanged

- **WHEN** a v5 session is recorded
- **THEN** the CSV header has no `DIO` column and `meta.json` has no `dio` object

### Requirement: Capture metadata records acquisition timeline discontinuities

Session recordings SHALL record detected acquisition timeline discontinuities
in `events.log` and additive counts in `meta.json` (`sync_gaps`,
`missing_frames`, `timeline_unknown`, `timeline_restarts`). These SHALL be
separate from the existing `lost_packets` sequence-gap count. CSV columns and
rows SHALL remain unchanged for v4/v5/v6, and legacy recordings SHALL remain
readable.

#### Scenario: Confident timeline gap is logged

- **WHEN** a recording receives a block whose `sync_tick` has a confident forward gap
- **THEN** `events.log` contains a timeline gap event with the missing frame count and tick
- **AND** `meta.json` counts include the gap event and missing frames
- **AND** `lost_packets` is not used for that local gap

#### Scenario: Unknown discontinuity is logged

- **WHEN** a discontinuity cannot be classified confidently while recording
- **THEN** `events.log` records an unknown timeline discontinuity event
- **AND** `meta.json` counts include `timeline_unknown`

#### Scenario: Restart is logged without fabricated loss

- **WHEN** a recording observes an explicit restart/epoch re-anchor
- **THEN** `timeline_restarts` increases and no fabricated missing frames are added

#### Scenario: CSV format is preserved

- **WHEN** a v4, v5 or v6 session is recorded with timeline gap tracking active
- **THEN** the CSV header and rows remain the same format as before this change
- **AND** legacy v5 session tests still pass

### Requirement: Triggered captures save frame-accurate pre/post windows with additive metadata

Triggered captures SHALL use the normal session folder (`data.csv`, `meta.json`,
`events.log`) with frame-accurate pre/post windows sliced inside blocks,
preserving original `sequence`, frame index, `tick`/DIO and CSV columns.
`time_s` SHALL start at zero for the first saved frame. `meta.json` SHALL add a
`trigger` object with config, time/frame/sequence and state; `events.log` SHALL
record trigger events. Other metadata and normal captures SHALL remain unchanged.

#### Scenario: Analog trigger captures exact pre/post rows

- **WHEN** an analog rising trigger fires inside a block with `pre_s=0.5` and
  `post_s=0.1`
- **THEN** the CSV contains the configured pre-trigger frames followed by the
  configured post-trigger frames starting at the trigger frame
- **AND** the trigger frame has the expected `sequence`, original `frame` index,
  `tick`/DIO values and capture-relative `time_s`
- **AND** `meta.json.trigger` records the source, edge, level, hysteresis,
  pre/post, mode and trigger time/frame/sequence
- **AND** `events.log` records the trigger event

#### Scenario: DIO trigger uses the v6 trailer

- **WHEN** a DIO masked-pattern trigger fires on a v6 stream
- **THEN** the saved `DIO` column values match the original frames around the
  trigger
- **AND** `meta.json.trigger` records the DIO mask, value and edge
- **AND** the CSV columns remain unchanged from normal v6 captures

#### Scenario: Triggered capture with a logged-channel subset

- **WHEN** triggered capture is configured to log only selected channels
- **THEN** the CSV contains only those channel columns in `HELLO` order plus the
  existing fixed/DIO columns
- **AND** the trigger metadata still records the actual trigger source even if
  it was not one of the logged channels

#### Scenario: Normal continuous capture is unchanged

- **WHEN** a session is recorded without trigger configuration
- **THEN** it has no required trigger metadata fields
- **AND** its CSV, `meta.json` and `events.log` behavior matches the previous
  release format

### Requirement: Incomplete triggered captures are marked failed rather than complete

If a triggered capture cannot receive its full post-trigger window because the
stream stops, disconnects or stalls, the partial session SHALL remain readable
but be marked incomplete/failed: `meta.json` SHALL use `status="incomplete"` and
a failed `trigger` state with reason/error, and `events.log` SHALL record an
incomplete event. The GUI SHALL warn and the trigger CLI SHALL return non-zero;
complete captures SHALL use completed status/state.

#### Scenario: Stream stops during post-trigger window

- **WHEN** the trigger fires and the stream stops or the active board
  disconnects before all configured post-trigger frames arrive
- **THEN** the partial CSV rows already received remain on disk
- **AND** `meta.json` contains `status="incomplete"` and a failed trigger state
  with a reason/error
- **AND** `events.log` contains a trigger incomplete event with the reason
- **AND** the GUI warns and the CLI returns non-zero rather than reporting a
  complete capture

#### Scenario: Stream stall timeout

- **WHEN** no valid blocks arrive for the configured stall timeout while the
  post-trigger window is incomplete
- **THEN** the capture is finalized as incomplete/failed with the timeout reason
- **AND** the trigger engine is disarmed/idle without waiting forever

#### Scenario: Complete triggered capture metadata

- **WHEN** all configured post-trigger frames arrive normally
- **THEN** `meta.json` records a completion status and completed trigger state
- **AND** the event log records the trigger save/completion event
- **AND** the CLI exits zero for that complete capture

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
