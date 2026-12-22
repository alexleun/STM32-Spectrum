# Spec Delta

## MODIFIED Requirements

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

## ADDED Requirements

### Requirement: Extended PA4 generator test frequency

The generator SHALL support frequencies up to 31.25 kHz using at least 32 table
points at the 1 MSPS DAC update limit, so on-board lab checks can drive higher
sample-rate presets without an external generator.

#### Scenario: High-frequency on-board tone

- **WHEN** the operator sets `SIG FREQ 31250` and `SIG ON`
- **THEN** PA4 outputs a periodic waveform at 31.25 kHz
- **AND** a spectrum capture at 100/200/500/1000 kSPS shows the expected tone without invalid packets
