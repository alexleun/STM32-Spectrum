# Spec Delta

## ADDED Requirements

### Requirement: Selectable high-rate spectrum presets

The firmware SHALL support spectrum rates 100000, 200000, 500000 and 1000000
SPS/channel using 15-cycle sampling time and TIM2 TRGO update periods derived
from the 72 MHz timer clock. The active rate SHALL be validated against the
conversion budget before being applied, and changing the rate SHALL reset the
TIM2 counter so the next trigger does not stall.

#### Scenario: Default rate

- **WHEN** the board boots without a rate change
- **THEN** packets report `sample_rate_hz=100000`

#### Scenario: Higher preset applies cleanly

- **WHEN** the host sends `RATE 500000` while idle and starts streaming
- **THEN** packets report `sample_rate_hz=500000`
- **AND** the host measures approximately 1953 packets/s and 500 kSPS/channel with 0 invalid packets

#### Scenario: 1 MSPS preset

- **WHEN** the host sends `RATE 1000000` while idle and starts streaming
- **THEN** packets report `sample_rate_hz=1000000`
- **AND** the host measures approximately 3906 packets/s and 1 MSPS/channel

#### Scenario: Conversion budget guards the rate

- **WHEN** a requested rate cannot fit the 27-cycle conversion in one trigger period
- **THEN** the board refuses the rate and keeps the previous one
