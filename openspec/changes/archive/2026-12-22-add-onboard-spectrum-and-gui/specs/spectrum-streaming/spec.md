# Spec Delta

## ADDED Requirements

### Requirement: Spectrum analysis configuration commands

The UDP control plane SHALL additionally accept `FORMAT RAW|SPECTRUM`,
`FFT <1024|2048|4096>`, `WINDOW <hann|blackmanharris|flattop>`, `AVG <1..64>`
and `FPS <1..50>`. Commands SHALL be accepted only while not streaming
(`ERR ... BUSY` otherwise), invalid values SHALL return an error without
changing state, and `STATUS`/`HELLO` SHALL report the active format and
analysis configuration plus `raw=1 spectrum=1` capability tokens.

#### Scenario: Format command validation

- **WHEN** the host sends `FORMAT SPECTRUM` while idle
- **THEN** the reply is `OK FORMAT spectrum` and `HELLO` reports `proto=8` and `format=spectrum`
- **WHEN** the host sends `FORMAT BAD` or `FORMAT RAW` while streaming
- **THEN** the board returns an error and keeps the previous format

#### Scenario: Analyzer config reported

- **WHEN** the host sends `STATUS` after `FFT 2048`, `WINDOW BLACKMANHARRIS`, `AVG 8`, `FPS 10`
- **THEN** the reply contains `fft=2048 window=blackmanharris avg=8 fps=10 bins=1025`
