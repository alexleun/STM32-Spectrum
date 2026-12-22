# spectrum-signal-generator Specification

## Purpose

Provides a controllable analog test signal from the board itself on PA4 for
loopback, skew, filter and calibration checks without an external generator.

## Requirements

### Requirement: Waveform selection

The board SHALL generate one of `sine`, `triangle`, `ramp`, `square`, `saw` or
`dc` on DAC1_OUT1 (PA4). `triangle` SHALL be symmetric, `ramp` SHALL be a rising
one-way ramp, and `saw` SHALL be a falling one-way ramp. The skew preset SHALL
be a triangle at 122.07 Hz, 2047 amplitude and 2048 offset (about 1 count/µs
rising slope). The selected waveform SHALL be reported by status.

#### Scenario: Default is off

- **WHEN** the board boots or resets
- **THEN** the generator is off and PA4 is at 0 V
- **AND** the status reply reports `state=off`

#### Scenario: Sine is selected

- **WHEN** the operator selects `sine` and switches the generator on
- **THEN** PA4 carries a sine wave at the configured frequency and amplitude

#### Scenario: Ramp slope is preserved

- **WHEN** the operator selects `triangle` at 122.07 Hz, 2047 amplitude and 2048 offset
- **THEN** the rising slope is about 1 count per microsecond

#### Scenario: One-way ramp shapes

- **WHEN** the operator selects `ramp` or `saw`
- **THEN** the output rises or falls linearly over one period and returns to the starting level at the period boundary

### Requirement: Selectable frequency, amplitude and offset

The generator SHALL accept a frequency from 1 Hz to 31.25 kHz, peak amplitude
0-2047 DAC counts and offset 0-4095 counts, and SHALL refuse settings whose
peak would leave 0-4095. Status SHALL report the current values. Out-of-range
arguments SHALL leave the output unchanged.

#### Scenario: Frequency is applied

- **WHEN** the operator sets 1000.0 Hz or 31250.0 Hz
- **THEN** the measured period on PA4 matches the requested frequency within 1 %

#### Scenario: Range is enforced

- **WHEN** the operator sets 0.5 Hz, 40 kHz, or an amplitude/offset combination outside the DAC range
- **THEN** the board replies with an error and the previous settings remain active

### Requirement: On, off and reset behavior

`SIG ON` SHALL start the output, `SIG OFF` SHALL stop the DAC and drive PA4 to
0 V, and `SIG RESET` SHALL restore sine at 1 kHz, 1 V peak and 1.65 V offset
while leaving the output off. The generator SHALL run independently of streaming
and SHALL stop on an acquisition fault or reset.

#### Scenario: Output stops cleanly

- **WHEN** the operator sends `SIG OFF`
- **THEN** PA4 settles at 0 V
- **AND** status reports `state=off`

#### Scenario: Reset restores defaults

- **WHEN** the operator sends `SIG RESET`
- **THEN** the stored waveform is sine at 1 kHz with the default amplitude and offset
- **AND** the output remains off until `SIG ON`

### Requirement: Generator control commands

The board SHALL accept `SIG`, `SIG ON|OFF`, `SIG WAVE <name>`, `SIG FREQ <hz>`,
`SIG AMP <counts>`, `SIG OFFSET <counts>` and `SIG RESET` on both the UDP
control plane and serial console. `SIG` without arguments SHALL return the
current waveform, frequency, amplitude, offset and on/off state. Invalid
arguments SHALL return an error and leave the output unchanged.

#### Scenario: Status query

- **WHEN** the operator sends `SIG`
- **THEN** the reply contains `state=`, `wave=`, `freq=`, `amp=` and `offset=`

#### Scenario: Invalid waveform

- **WHEN** the operator sends `SIG WAVE noise`
- **THEN** the board replies with an error listing supported waveforms
- **AND** the current waveform continues

### Requirement: Extended PA4 generator test frequency

The generator SHALL support frequencies up to 31.25 kHz using at least 32 table
points at the 1 MSPS DAC update limit, so on-board lab checks can drive higher
sample-rate presets without an external generator.

#### Scenario: High-frequency on-board tone

- **WHEN** the operator sets `SIG FREQ 31250` and `SIG ON`
- **THEN** PA4 outputs a periodic waveform at 31.25 kHz
- **AND** a spectrum capture at 100/200/500/1000 kSPS shows the expected tone without invalid packets
