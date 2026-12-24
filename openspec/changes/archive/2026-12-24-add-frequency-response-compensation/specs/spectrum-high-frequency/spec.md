# Spec Delta

## ADDED Requirements

### Requirement: HF Max hold response calibration

The HF GUI SHALL save the CH0 raw Max hold trace as a versioned
`*.spectrum-response.json` calibration file containing HF GUI metadata and
raw max-hold dBFS values. Saving without accumulated Max hold frames SHALL show
a visible error, and saved values SHALL remain raw even while compensation is
enabled.

#### Scenario: HF Max hold save

- **WHEN** CH0 has accumulated Max hold frames and the operator saves Max hold calibration
- **THEN** a `*.spectrum-response.json` file with `source_gui="spectrum_hf"` and channel `ch0` is written
- **AND** saving without Max hold frames shows an error and writes nothing

### Requirement: HF adjustable response compensation

The HF GUI SHALL load CH0 response calibration files and apply optional
user-adjustable compensation to the live CH0 spectrum, peak/cursor readouts,
live markers, hold/average trace display and CSV export. Settings SHALL
provide max/fixed/frequency reference, strength 0–100%, offset dB, smoothing
bins and max boost/cut clamps; raw HF frames, reference captures and waterfall
logs SHALL stay unchanged.

#### Scenario: HF compensation with adjustable calculation

- **WHEN** a CH0 response calibration is loaded and compensation is enabled or its strength/offset/smoothing/clamps are changed
- **THEN** corrected HF CH0 spectrum and readouts update immediately and remain clamped to configured limits
- **AND** raw reference overlay, waterfall logs and saved response calibration remain uncompensated

#### Scenario: HF interpolation and errors

- **WHEN** calibration metadata differs from the live HF rate/FFT, or an invalid/wrong-GUI file or out-of-range reference frequency is used
- **THEN** correction interpolates onto live CH0 bins with DC bypassed and zero outside-range correction
- **AND** invalid inputs show a visible error without stopping the HF stream or changing raw data
