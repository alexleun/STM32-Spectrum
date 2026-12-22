# Spec Delta

## ADDED Requirements

### Requirement: Protocol v9 phase-difference chunks

Protocol v9 SHALL use the 32-byte header and 16-byte spectrum metadata of v8
with chunks of up to 192 bins. Payload SHALL be planar CH0 uint16 magnitudes,
CH1 uint16 magnitudes, then int16 CH1-minus-CH0 phase in 0.01° units
(-18000..18000), length 16 + 6*bin_count (datagram <=1200 bytes). Spectrum
mode HELLO SHALL report proto=9; host SHALL accept v7, v8 and v9.

#### Scenario: v9 chunk shape and reassembly

- **WHEN** a 4096-point frame (2049 bins) is sent as v9 chunks
- **THEN** it arrives as 11 chunks with bin_start 0,192,...1920
- **AND** each payload is 16+6*bin_count bytes and the host reassembles magnitudes and phase per bin

#### Scenario: Common tone phase near zero

- **WHEN** the same PA4 tone drives A0 and A1 and FORMAT SPECTRUM streams v9 at 100 kSPS or 1 MSPS
- **THEN** the reported CH1-CH0 phase at the peak is near 0° and 0 board drops occur

#### Scenario: v8 compatibility remains

- **WHEN** the host decodes a v8 magnitude-only frame or a v7 raw packet
- **THEN** it still produces valid frames/packets and GUI phase is unavailable rather than failing
