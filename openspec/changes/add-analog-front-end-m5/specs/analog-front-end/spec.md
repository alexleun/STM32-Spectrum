# Spec Delta

## Purpose

Defines the M5 dual-channel analog front end for the STM32-Spectrum NUCLEO
input path: conditioning, protection, anti-alias filtering, matching and
bench characterization needed for real-signal spectrum measurements.

## ADDED Requirements

### Requirement: Matched dual-channel conditioning

Each input channel SHALL provide AC/DC coupling selection, mid-rail VDDA/2 bias
in AC mode, protection and a buffered drive to PA3 (CH0) and PC0 (CH1). Both
channels SHALL use the same topology and component values, targeting gain match
within ±0.5 dB and channel phase mismatch within 2° over 1 kHz–100 kHz.

#### Scenario: AC-coupled input is centered

- **WHEN** a 1 kHz, 1 Vpp sine is applied with AC coupling selected
- **THEN** the ADC input is centred near 1.65 V without clipping or DC shift

#### Scenario: Common tone matches across channels

- **WHEN** the same tone is split to both inputs at 1 kHz and 100 kHz
- **THEN** measured CH0/CH1 amplitudes agree within ±0.5 dB and phase agrees within 2°

### Requirement: Input range and protection

The front end SHALL provide a direct 1x range for signals up to 3.3 Vpp around
bias and an attenuated range of at least 10:1, with series current limiting and
rail clamps so that at least ±15 V applied to the connector causes no damage or
latch-up. Input impedance SHALL be at least 100 kΩ in the direct range.

#### Scenario: Direct range full swing

- **WHEN** a ±1.5 V signal around bias is applied in the 1x range
- **THEN** the signal reaches the ADC without clipping and protection diodes stay off

#### Scenario: Overvoltage is clamped

- **WHEN** ±15 V is applied with the attenuated range selected
- **THEN** the ADC input remains within 0–3.3 V and the front end continues operating after removal

### Requirement: Anti-alias filtering and ADC drive

Each channel SHALL include a low-pass anti-alias filter with -3 dB cutoff
between 350 kHz and 450 kHz, at least 20 dB attenuation at 1 MHz and passband
flatness within ±0.5 dB from 10 Hz to 100 kHz. The output drive SHALL settle
for both 15-cycle (≤500 kSPS) and 3-cycle (1 MSPS) ADC sampling, with a series
resistor isolating the op-amp from the ADC sampling capacitance.

#### Scenario: Passband and stopband

- **WHEN** frequency response is swept from 10 Hz to 2 MHz
- **THEN** 10 Hz–100 kHz is within ±0.5 dB, -3 dB is in 350–450 kHz, and 1 MHz is attenuated by at least 20 dB

#### Scenario: 1 MSPS acquisition remains accurate

- **WHEN** a 31.25 kHz full-scale tone is sampled at 1 MSPS with the front end installed
- **THEN** the on-board FFT peak level is within ±1 dB of the calibrated input level with 0 board drops

### Requirement: Prototype build and power

The M5 prototype SHALL be a two-channel breadboard/perfboard assembly powered
from the NUCLEO 3.3 V rail, with per-IC decoupling, a common low-impedance
ground, labelled test points for input/bias/filter/output and documented
schematic, wiring and BOM. Power and bias rails SHALL be checked before
connecting the ADC inputs.

#### Scenario: Bring-up without ADC connection

- **WHEN** the prototype is powered and checked with the outputs disconnected from the NUCLEO
- **THEN** the 3.3 V supply, mid-rail bias (~1.65 V) and quiescent current are within documented limits

#### Scenario: Installed acquisition

- **WHEN** both channels are connected to PA3/PC0 and grounded at the input reference
- **THEN** raw and spectrum captures run with no ADC overrange/fault and documented noise floor

### Requirement: M5 characterization and calibration

The M5 work SHALL record bench measurements for input-referred noise, frequency
response, THD/SFDR/ENOB, CH0/CH1 crosstalk, alias rejection, input impedance and
gain/offset calibration at 100 kSPS and 1 MSPS using the on-board FFT/raw
tools. Measured calibration SHALL be documented and calibrated tone amplitude
SHALL be within ±1 dB of the expected level.

#### Scenario: Characterization report

- **WHEN** the prototype is tested with shorted input, 1 kHz/10 kHz/31.25 kHz PA4 or external tone, and an above-Nyquist tone
- **THEN** `docs/AFE_M5.md` records the measured noise floor, flatness, THD/SFDR/ENOB, crosstalk, alias attenuation, input impedance and calibration

#### Scenario: End-to-end calibrated spectrum

- **WHEN** a known 1 kHz or 31.25 kHz tone is applied and captured in `FORMAT SPECTRUM`
- **THEN** the reported dBFS is within ±1 dB of the calculated input level using the documented calibration
