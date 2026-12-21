# Spec Delta

## ADDED Requirements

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
