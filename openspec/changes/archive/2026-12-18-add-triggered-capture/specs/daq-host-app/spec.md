# Spec Delta

## ADDED Requirements

### Requirement: Host evaluates analog and DIO trigger conditions frame-accurately

The host SHALL support host-side triggered capture on the single active board
with validated analog and DIO trigger configurations. Analog conditions SHALL
evaluate rising, falling or either threshold edges in raw ADC counts with
hysteresis; DIO conditions SHALL evaluate masked 16-bit pattern
`(DIO & mask) == value` transitions on v6 data. Conditions SHALL be evaluated
at sample-frame resolution and locate the first qualifying frame inside a block.

#### Scenario: Analog rising edge with hysteresis

- **WHEN** the armed analog trigger is rising with level `2048` and hysteresis
  `16` and the signal is below `2032` then reaches `2048` or above
- **THEN** the capture triggers on the first frame at or above `2048`
- **AND** noise that crosses above `2048`, returns below it, and stays above
  `2032` does not re-trigger until the hysteresis condition is satisfied again

#### Scenario: Analog falling and either edges

- **WHEN** the trigger edge is `falling` or `either`
- **THEN** the matching first frame in the configured direction is selected
- **AND** `either` triggers on the first qualifying transition in either
  direction

#### Scenario: DIO masked-pattern transition

- **WHEN** the DIO trigger uses `mask=0x0008` and `value=0x0008` with edge
  `rising`
- **THEN** it triggers on the first frame where `(word & 0x0008) == 0x0008`
  after a frame where the masked condition was false
- **AND** the falling and either variants match the corresponding truth
  transitions

#### Scenario: Trigger inside a block

- **WHEN** the qualifying sample is at frame index 17 of a 40-frame block
- **THEN** the trigger metadata records that block sequence and frame index
- **AND** the capture's trigger frame and pre/post window are positioned from
  that exact frame rather than from the start or end of the block

#### Scenario: Legacy stream without DIO cannot use a DIO trigger

- **WHEN** the operator attempts to arm a DIO trigger on a v4 or v5 stream
  without a DIO trailer
- **THEN** the host refuses the configuration with a clear error
- **AND** analog triggers remain available on legacy streams

#### Scenario: Invalid trigger configuration is refused

- **WHEN** the source channel is unknown, the mask is zero, the threshold or
  hysteresis is invalid, or pre/post durations are outside their limits
- **THEN** the host returns an error without changing the active armed
  configuration

### Requirement: Triggered capture state and incomplete handling are explicit

The host SHALL expose explicit trigger states (`idle`, `arming`, `armed`,
`triggered`, `saving`, `complete`, `incomplete`) for the active board. Arming
SHALL wait for pre-trigger history, and cancelling before a trigger SHALL create
no folder. If the stream stops or stalls before the post-trigger window
completes, the host SHALL mark the partial capture failed/incomplete and report
it as an error rather than success.

#### Scenario: Arming waits for pre-trigger history

- **WHEN** the operator arms a trigger with a 0.5 s pre-trigger window
- **THEN** the state is `arming` until at least 0.5 s of block history is
  available
- **AND** an early event before history is filled does not produce a capture
  missing its configured pre-trigger window

#### Scenario: Cancel before trigger creates no folder

- **WHEN** the operator cancels while `arming` or `armed` and no trigger has
  fired
- **THEN** the state returns to `idle`
- **AND** no capture folder is created

#### Scenario: Complete triggered capture

- **WHEN** the trigger fires and all configured post-trigger frames arrive
- **THEN** the state transitions through `saving` to `complete`
- **AND** the GUI reports success with the capture folder and the CLI returns
  zero on a complete capture

#### Scenario: Stream stops before post-trigger completion

- **WHEN** the stream stops, disconnects or stalls before the post-trigger
  window finishes
- **THEN** the partial capture remains on disk with an incomplete/failed status
  and reason
- **AND** the GUI shows a warning rather than success
- **AND** a triggered CLI capture returns a non-zero status

#### Scenario: Repeat mode respects holdoff and count

- **WHEN** repeat mode is configured with a holdoff and a capture count limit
- **THEN** the engine re-arms only after each capture completes and the holdoff
  has elapsed
- **AND** it stops after the configured count or on cancel, with a separate
  folder per capture

#### Scenario: Normal recording and triggered capture do not overlap

- **WHEN** a normal continuous recording is active
- **THEN** arming triggered capture is refused with a clear error
- **AND** an active triggered capture refuses starting a conflicting normal
  recording

### Requirement: Triggered capture is controlled consistently from GUI, console and CLI

The GUI, console interpreter and CLI SHALL share trigger validation, state
semantics and capture behavior. The console SHALL expose `trigger`
configuration/arm/cancel/status/timeout commands, `daq capture` SHALL accept
equivalent trigger options, and the GUI SHALL provide a Trigger dialog or dock
with Arm/Cancel, live state and errors. Normal non-triggered capture behavior
SHALL remain unchanged.

#### Scenario: Console and CLI configure the same trigger

- **WHEN** an operator configures an analog or DIO trigger with the same
  source, edge, level/hysteresis or mask/value, pre/post, mode and holdoff
  through the console and through `daq capture` options
- **THEN** both produce the same validated trigger configuration and metadata

#### Scenario: GUI trigger workflow

- **WHEN** the operator arms a valid trigger in the GUI and the simulator or
  board produces the condition
- **THEN** the dialog shows the live state transitions and completion/error
- **AND** the active trend displays a trigger marker at the triggered capture
  time
- **AND** the saved folder or incomplete warning is reported to the operator

#### Scenario: Invalid console/CLI input leaves state unchanged

- **WHEN** a malformed trigger command or CLI option is entered
- **THEN** an error is reported and the prior armed configuration/state is
  unchanged

#### Scenario: Normal capture regression

- **WHEN** the existing continuous `daq capture --seconds` or GUI Record flow
  runs without trigger options
- **THEN** it creates the same continuous session format and behavior as before
  this change
