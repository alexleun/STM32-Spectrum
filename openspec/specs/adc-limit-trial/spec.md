# adc-limit-trial Specification

## Purpose

Defines the opt-in STM32F746 ADC physical-limit trial: extended dual-channel
rates and clock profiles, single-channel interleaved and triple-ADC exploratory
modes, truthful trial telemetry, bandwidth-reduction evaluation and documented
bench verification while preserving production release behavior.

## Requirements

### Requirement: Trial modes are opt-in and preserve release behavior

The ADC physical-limit trial SHALL be compiled only behind an explicit opt-in
build option (default off). Release firmware defaults, existing rate presets,
raw v7 / spectrum v9 behavior and host package behavior SHALL remain unchanged
unless a trial build is selected. Trial status/telemetry SHALL report the
actual ADC mode, ADC clock, per-channel rate and aggregate rate.

#### Scenario: Release build remains unchanged

- **WHEN** firmware is built without the trial option
- **THEN** boot default remains RAW v7 at 100 kSPS with the existing
  `100/200/500/1000 kSPS` presets and unchanged protocol behavior
- **AND** no trial commands or triple-ADC modes are active

#### Scenario: Trial telemetry is truthful

- **WHEN** a trial build runs in an extended clock, rate or triple-ADC mode
- **THEN** `HELLO`/`STATUS` report actual mode, ADC clock and measured rates
  rather than only nominal preset values

### Requirement: Extended dual-channel sampling trial

The trial firmware SHALL allow testing dual-channel 12-bit acquisition from
1 MSPS up to the 27 MHz ADC-clock ceiling (1.8 MSPS/ch) and, behind an
explicit clock profile, 2.4 MSPS/ch at a legal 36 MHz ADC clock. It SHALL
record sustained stream results, board drops/errors and host invalid/lost
counters and identify the practical ceiling including Ethernet, ring and CPU
limits.

#### Scenario: Current-clock ceiling sweep

- **WHEN** the trial sweeps 1.0, 1.2, 1.5 and 1.8 MSPS/ch at 27 MHz ADC clock
- **THEN** each rate reports actual effective SPS/ch, packet rate, drops/errors
  and FFT/CPU behavior, identifying the highest sustainable point

#### Scenario: 36 MHz ADC clock profile

- **WHEN** the trial selects a legal 36 MHz ADC-clock profile and 2.4 MSPS/ch
- **THEN** the trial reports whether sustained raw v7 streaming fits within
  the Ethernet/LwIP/ring budget and documents any required fallback such as
  decimation, burst capture or on-board FFT

### Requirement: Single-channel high-speed and bandwidth-reduction track

The trial SHALL provide a single-channel high-speed path using dual interleaved
(ADC1+ADC2) and triple interleaved (ADC1+ADC2+ADC3) modes in addition to the
dual-channel simultaneous path, and SHALL evaluate bandwidth-reduction options
when 100 Mbps Ethernet is the limit: on-board FFT/decimation, 12-bit sample
packing, MTU-sized packet/block sizing, burst capture and rate/channel
reduction.

#### Scenario: Single-channel interleaved sweep

- **WHEN** the trial runs single-channel dual interleaved at 3.6/4.8 MSPS and
  triple interleaved at 5.4/7.2 MSPS
- **THEN** it records data ordering, interleave spurs/ENOB, sustained raw
  ceiling and which bandwidth-reduction path (if any) supports each rate

#### Scenario: LAN-limit workaround comparison

- **WHEN** raw 16-bit streaming exceeds the practical Ethernet limit
- **THEN** the trial compares on-board FFT/decimation, 12-bit packing,
  MTU-sized blocks and burst capture, reporting bandwidth, CPU/ring cost and
  loss of raw waveform

### Requirement: Triple-ADC exploratory modes

The trial SHALL probe ADC1+ADC2+ADC3 in both regular-simultaneous (three
channels) and interleaved (single channel) modes, verifying ADC3 clock/pins,
HAL multi-mode settings, DMA sample ordering, data correctness, interleave
spurs/ENOB and maximum usable aggregate rate. The trial SHALL NOT silently
change production two-channel protocol semantics for these modes.

#### Scenario: Triple regular simultaneous validation

- **WHEN** the trial runs ADC1+ADC2+ADC3 regular simultaneous mode at a low
  rate then high rate
- **THEN** three channel streams are correctly ordered and matched with
  documented maximum rate and transport limits (raw 3-channel 2.4 MSPS exceeds
  100 Mbps)

#### Scenario: Triple interleaved validation

- **WHEN** the trial runs triple interleaved mode on one channel at 5.4 MSPS
  (27 MHz ADC clock) and 7.2 MSPS (36 MHz ADC clock)
- **THEN** ordering, timing/skew, interleave spurs and effective ENOB are
  measured and the maximum usable rate/capture path is recorded

### Requirement: Physical-limit trial reporting and 2.7 MHz verdict

The trial SHALL document test setup, clock tree, results, failures and verdict
in `docs/adc_limit_trial/` and SHALL explicitly resolve whether the claimed
"2.7 MHz" operation is 12-bit, reduced-resolution, overclocked or unsupported.
Out-of-spec overclock SHALL be isolated, labeled unsupported and never enabled
by default.

#### Scenario: Results and decision recorded

- **WHEN** the trial phases complete (or are stopped)
- **THEN** `docs/adc_limit_trial/RESULTS.md` contains measured data and a
  verdict on 2.7 MHz and all-ADC modes
- **AND** any production follow-up is a separate change rather than hidden in
  the trial build
