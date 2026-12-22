# spectrum-acquisition Specification

## Purpose

Defines the boot-default dual-channel simultaneous-sampling acquisition path for
STM32-Spectrum: ADC1+ADC2 at 100 kSPS per channel with hardware timer trigger,
circular DMA, bounded block queue and explicit fault/loss accounting.

## Requirements

### Requirement: Boot-default dual-channel simultaneous sampling

The firmware SHALL boot directly into spectrum acquisition without a mode
command. It SHALL sample two inputs simultaneously on ADC1+ADC2 regular
simultaneous mode at 100 kSPS/channel as 12-bit right-aligned unsigned values:
`CH0 = A0 (PA3, IN3)`, `CH1 = A1 (PC0, IN10)`. Acquisition SHALL use TIM2 TRGO
update hardware trigger and circular DMA on `ADC->CDR` with no TIM2 update ISR.

#### Scenario: Nominal spectrum rate

- **WHEN** the board boots and the host captures a stream
- **THEN** packets report `sample_rate_hz=100000`, 2 channels and 256 frames
- **AND** the host measures approximately 390.6 packets/s and 100 kSPS per channel

#### Scenario: Hardware timer trigger route

- **WHEN** spectrum acquisition runs on the bench
- **THEN** conversion cadence is paced by TIM2 TRGO updates with no software trigger in the trigger path
- **AND** the rate diagnostic matches 100 kSPS within tolerance

#### Scenario: Both ADCs sample the same instant

- **WHEN** a common tone is wired from PA4 to both A0 and A1 and a v7 capture is analyzed
- **THEN** CH0 and CH1 carry the same waveform with zero systematic sample lag within measurement resolution
- **AND** no fixed multi-microsecond offset remains between the two channels

#### Scenario: Unsupported spectrum rate is refused

- **WHEN** the host sends `RATE 10000` while idle
- **THEN** the board replies with an error and the rate remains 100000

#### Scenario: Supported spectrum rate is idempotent

- **WHEN** the host sends `RATE 100000` while idle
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

- **WHEN** an acquisition fault is detected or injected
- **THEN** the board reports the fault on the serial status line
- **AND** stops publishing new spectrum blocks

### Requirement: Spectrum acquisition diagnostics

The firmware SHALL expose acquisition health through `STATUS` and the periodic
serial status line, including the measured per-channel rate and block, drop and
error counters. Descriptors SHALL identify CH0 and CH1 with units and nominal
scale.

#### Scenario: Serial status shows spectrum acquisition

- **WHEN** the serial console is monitored
- **THEN** periodic lines show the measured spectrum rate and block/drop/error counters

#### Scenario: HELLO describes channels

- **WHEN** the host sends `HELLO`
- **THEN** the reply reports `proto=7`, `ch=2`, `frames=256`, `rate=100000`, `dio=0`
- **AND** two `CH` descriptor lines name CH0 and CH1 in packet order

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
