# Spec Delta

## ADDED Requirements

### Requirement: Save Max hold frequency-response calibration

The production GUI SHALL save the selected live trace channel's raw Max hold
trace as a versioned `*.spectrum-response.json` calibration file with channel,
sample rate, FFT size, window, average, bin count and raw max-hold dBFS values.
Saving without accumulated Max hold frames SHALL show a visible error, and the
saved response SHALL never include compensation correction values.

#### Scenario: Save CH0 or CH1 Max hold

- **WHEN** Max hold has accumulated frames on the selected live channel and the operator saves Max hold calibration
- **THEN** a versioned response JSON file is written containing the raw max-hold dBFS values and frame metadata for that channel
- **AND** saved values match the raw accumulator even when compensation is enabled

#### Scenario: Save without Max hold data

- **WHEN** the operator invokes Save Max Hold before any Max hold frames exist
- **THEN** a visible status error is shown and no file is written

### Requirement: Adjustable frequency-response compensation

The production GUI SHALL load response calibration files and apply optional
user-adjustable compensation to live CH0/CH1 spectrum curves, peak/cursor
readouts, live marker readings/deltas, hold/average trace display and CSV
export. Settings SHALL include reference mode (max/fixed/frequency) with
reference dBFS or frequency, strength 0–100%, offset dB, smoothing bins and
max boost/cut clamps; raw frames, reference captures and saved waterfall logs
SHALL remain unmodified.

#### Scenario: Load and enable compensation

- **WHEN** a calibration file is loaded, compensation is enabled with Max reference and default clamps
- **THEN** live spectrum/readouts/markers/traces/CSV show corrected dB values with the response dip boosted and flattened toward the reference level
- **AND** disabling compensation restores raw values immediately

#### Scenario: Adjust calculation without new frames

- **WHEN** the operator changes strength, offset, smoothing, reference mode or boost/cut limits
- **THEN** corrected live displays update immediately
- **AND** correction is clamped to the configured boost/cut limits

#### Scenario: Rate/FFT mismatch and DC/outside range

- **WHEN** the live rate/FFT differs from the calibration metadata or has bins outside the calibrated range
- **THEN** correction is linearly interpolated onto live bins, the DC bin receives no correction, and outside-range bins use 0 dB correction

#### Scenario: Project persistence and invalid files

- **WHEN** a project with compensation settings and embedded calibration is saved and loaded
- **THEN** the settings, calibration and enabled state restore
- **AND** invalid/wrong-GUI files or an out-of-range reference frequency show a visible error without changing raw data or stream state
