# spectrum-high-frequency Specification

## Purpose

Defines the single-channel maximum-SPS High-Frequency firmware variant and its
cloned CH0-only PySide6 High-Frequency GUI, including profile controls,
extended frequency range up to Nyquist, marker/export behavior and packaging.

## Requirements

### Requirement: Single-channel maximum-SPS firmware variant

The firmware SHALL provide an opt-in single-channel high-frequency build
variant for CH0 = PA3/IN3 using ADC1+ADC2+ADC3 triple interleaved mode with
on-board spectrum analysis. Its default maximum sustainable profile SHALL be
5.4 MSPS aggregate (27 MHz ADC clock); a 7.2 MSPS/36 MHz profile SHALL be
selectable but marked experimental. Production dual-channel firmware defaults
SHALL remain unchanged.

#### Scenario: HF firmware boots single channel max SPS

- **WHEN** the HF firmware variant boots on the trial board
- **THEN** `HELLO`/`STATUS` report triple-interleaved single-channel mode,
  5.4 MSPS aggregate rate and 27 MHz ADC clock
- **AND** on-board v9 spectrum frames arrive with CH0 as the authoritative
  single-channel spectrum

#### Scenario: HF profile selection is truthful

- **WHEN** the operator selects dual-interleaved (3.6/4.8 MSPS),
  triple-interleaved or experimental 7.2 MSPS while idle
- **THEN** the board applies the mode/clock/rate and reports actual mode, ADC
  clock, resolution and aggregate rate
- **AND** configuration changes are refused while streaming

### Requirement: Cloned single-channel high-frequency GUI

The host SHALL provide a separate cloned PySide6 High-Frequency GUI launched by
`stm32-spectrum hf` or `python -m stm32spectrum.gui.spectrum_hf_app`. It SHALL
show CH0-only spectrum, waterfall, markers, traces and readouts, hide CH1,
phase, difference/ratio and CH1-waterfall controls, hold the shared data-port
PID lock, and leave the existing dual-channel GUI unchanged.

#### Scenario: Launch HF GUI and configure board

- **WHEN** the operator runs `stm32-spectrum hf --board 192.168.1.61 --data-port 5002`
- **THEN** the window sends HF mode/clock/resolution/rate and analyzer
  configuration, starts streaming and displays CH0-only spectrum/waterfall
- **AND** a second instance is refused by the data-port PID lock

#### Scenario: Single-channel UI only

- **WHEN** the HF window is inspected
- **THEN** CH1, phase plot, difference/ratio traces and CH1 waterfall options
  are absent, and markers/traces operate on CH0

### Requirement: HF frequency range and markers up to Nyquist

The HF GUI SHALL provide dynamic frequency Start/Stop controls up to active
Nyquist (1800/2700/3600 kHz at 3.6/5.4/7.2 MSPS), Full span, in-plot marker
anchoring, range-limited Peak Marker and automatic Hz/kHz/MHz frequency
formatting. Marker rows SHALL be selectable for individual deletion; Clear
markers removes all.

#### Scenario: Select high-frequency range

- **WHEN** the 5.4 MSPS profile is active and Start=10 kHz, Stop=2700 kHz
- **THEN** the spectrum and CH0 waterfall display 10–2700 kHz
- **AND** Peak Marker only selects peaks within that range
- **AND** marker table frequency/delta columns display automatic Hz/kHz/MHz units

#### Scenario: Max span at 5.4 MSPS

- **WHEN** the operator clicks Full span on the 5.4 MSPS profile
- **THEN** Start=0 kHz and Stop=2700 kHz

#### Scenario: HF marker selection and deletion

- **WHEN** two CH0 markers exist and the operator selects one marker row and deletes it
- **THEN** only the selected marker is removed and remaining markers are renumbered and redrawn

### Requirement: HF GUI tests, packaging and documentation

The HF variant SHALL be covered by offscreen GUI/profile tests, include a
portable `STM32-Spectrum-HF.exe` packaging target and update host/release
documentation without changing existing production GUI behavior.

#### Scenario: HF package and docs

- **WHEN** the portable release is built
- **THEN** it contains `STM32-Spectrum-HF.exe` alongside the existing
  `STM32-Spectrum.exe` and `stm32-spectrum-cli.exe`
- **AND** tests and documentation cover `stm32-spectrum hf` and HF firmware
  build/flash commands

### Requirement: HF live CH0 trace toggle

The HF GUI SHALL provide a `CH0 live` checkbox (default checked) that controls
visibility of the live CH0 spectrum trace independently of the Max hold, Min
hold and Average trace toggles. Unchecking it SHALL leave selected hold/average
traces visible.

#### Scenario: Show only hold and average traces

- **WHEN** Max hold is enabled and `CH0 live` is unchecked
- **THEN** the live CH0 curve is hidden and the Max hold trace remains visible
- **AND** re-checking `CH0 live` restores the live CH0 curve

#### Scenario: Default restores CH0 live

- **WHEN** the operator clicks Default
- **THEN** `CH0 live` is checked again
