# Spec Delta

## Purpose

Provides a bench-verifiable dual-channel simultaneous-sampling acquisition mode
for spectrum analysis alongside the inherited DAQ baseline.

## ADDED Requirements

### Requirement: Selectable spectrum acquisition mode

The firmware SHALL keep the inherited 17-channel DAQ mode as the boot default
and SHALL provide a runtime-selectable spectrum mode through the `MODE`
control command, UDP port 5000, and the serial console. Switching modes SHALL
require streaming to be stopped, and spectrum mode SHALL require the standalone
clock role. Switching back to DAQ mode SHALL restore the inherited 10 kSPS
acquisition path.

#### Scenario: Boot default is inherited DAQ

- **WHEN** the board resets and the host sends `MODE` or `HELLO`
- **THEN** the board reports mode `daq`, protocol 6, 17 channels and 10 kSPS

#### Scenario: Switch to spectrum while idle

- **WHEN** the board is streaming off in standalone DAQ mode and the host sends `MODE SPECTRUM`
- **THEN** the board replies `OK MODE spectrum`
- **AND** `MODE` and `HELLO` report mode `spectrum`, protocol 7, 2 channels, 256 frames and 100000 Hz

#### Scenario: Switch modes while streaming is refused

- **WHEN** a stream is active and the host sends `MODE SPECTRUM` or `MODE DAQ`
- **THEN** the board replies `ERR MODE BUSY` and the current mode and stream stay unchanged

#### Scenario: Switch back to DAQ restores baseline

- **WHEN** the host sends `MODE SPECTRUM`, then `MODE DAQ` without streaming
- **THEN** the board reports mode `daq`, 17 channels and 10 kSPS
- **AND** subsequent DAQ packets are valid protocol v6 blocks with 40 frames and 17 analog channels plus the DIO trailer

#### Scenario: Spectrum requires standalone clock role

- **WHEN** the board is in master or slave clock role and the host sends `MODE SPECTRUM`
- **THEN** the board refuses the request and remains in DAQ mode
- **AND** the response states that spectrum mode requires the standalone role

### Requirement: Dual-channel simultaneous sampling at 100 kSPS

Spectrum mode SHALL sample two analog inputs simultaneously on every trigger
using ADC1 and ADC2 regular simultaneous mode at 100 kSPS per channel. The
channels SHALL be `CH0 = A0 (PA3, ADC1/ADC2_IN3)` and `CH1 = A1 (PC0,
ADC1/ADC2_IN10)`, converted as 12-bit right-aligned unsigned values. The
acquisition SHALL use the hardware TIM2 TRGO update trigger and circular DMA on
the dual-mode common data register, and SHALL NOT use the TIM2 update interrupt.

#### Scenario: Nominal spectrum rate

- **WHEN** spectrum mode is selected and the host captures a stream
- **THEN** packets report `sample_rate_hz=100000`, 2 channels and 256 frames
- **AND** the host measures approximately 390.6 packets/s and 100 kSPS per channel

#### Scenario: Hardware timer trigger route

- **WHEN** spectrum acquisition runs on the bench
- **THEN** conversion cadence is paced by TIM2 TRGO updates with no software trigger in the trigger path
- **AND** the rate diagnostic matches the configured 100 kSPS within tolerance

#### Scenario: Both ADCs sample the same instant

- **WHEN** a common tone is wired from PA4 to both A0 and A1 and a v7 capture is analyzed
- **THEN** CH0 and CH1 carry the same waveform with zero systematic sample lag within measurement resolution
- **AND** no fixed multi-microsecond offset remains between the two channels

#### Scenario: Unsupported spectrum rate is refused

- **WHEN** the board is in spectrum mode and the host sends `RATE 10000`
- **THEN** the board replies with an error and the rate remains 100000

#### Scenario: Supported spectrum rate is idempotent

- **WHEN** the board is in spectrum mode while idle and the host sends `RATE 100000`
- **THEN** the board replies `OK RATE 100000`

### Requirement: Paired spectrum block queue and loss accounting

Spectrum acquisition SHALL publish fixed 256-frame blocks containing one
unsigned 16-bit sample for CH0 and one for CH1 per frame through a fixed-capacity
SPSC ring. A full ring SHALL discard the newest incoming block, keep queued
blocks intact, and increment a drop counter. DMA/ADC errors and faults SHALL be
counted and reported without hanging acquisition or the main loop.

#### Scenario: Spectrum block boundaries

- **WHEN** a spectrum stream is captured
- **THEN** every packet contains 256 pairs of `(CH0, CH1)` samples in frame order
- **AND** the sequence numbers are contiguous except for an initial ARP-related gap

#### Scenario: Consumer stall is reported

- **WHEN** the consumer stops draining the spectrum ring for longer than its depth
- **THEN** the drop counter increases
- **AND** acquisition continues and recovers when draining resumes

#### Scenario: Fault stops spectrum acquisition safely

- **WHEN** an acquisition fault is detected or injected in spectrum mode
- **THEN** the board reports the fault on the serial status line
- **AND** stops publishing new spectrum blocks

### Requirement: Spectrum mode diagnostics and discovery

Spectrum mode SHALL expose its identity, rate, channel descriptors and health
through `HELLO`, `STATUS` and the periodic serial status line. Descriptors
SHALL identify CH0 and CH1 with units and nominal scale. The serial status line
SHALL show the active mode, measured per-channel rate and block/drop/error
counters.

#### Scenario: HELLO describes spectrum capture

- **WHEN** the board is in spectrum mode and the host sends `HELLO`
- **THEN** the reply reports `proto=7`, `ch=2`, `frames=256`, `rate=100000`, `dio=0`
- **AND** two `CH` descriptor lines name CH0 and CH1 in packet order

#### Scenario: STATUS reflects active mode

- **WHEN** the host sends `STATUS` in spectrum mode
- **THEN** the reply includes `mode=spectrum`, `channels=2` and the active spectrum rate

#### Scenario: Serial status shows spectrum acquisition

- **WHEN** the serial console is monitored in spectrum mode
- **THEN** periodic lines show the measured spectrum rate and spectrum block/drop/error counters
