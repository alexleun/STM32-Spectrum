# Spec Delta

## ADDED Requirements

### Requirement: Export spectrum frame and screenshot

The GUI SHALL provide Export CSV and Save Screenshot actions. CSV SHALL contain
frequency_hz, ch0_dbfs, ch1_dbfs, ch1_minus_ch0_db, ch1_over_ch0_db and
phase_deg (when available), plus metadata for rate, fft_size, window, avg and
frame_seq. Screenshot SHALL save the spectrum/waterfall view as PNG. Errors
SHALL be shown without stopping streaming.

#### Scenario: Export current frame to CSV

- **WHEN** the operator exports a frame while streaming
- **THEN** the CSV has one row per bin with frequency and both channel dBFS values plus metadata
- **AND** streaming continues unchanged

#### Scenario: Export error is visible

- **WHEN** the target path cannot be written
- **THEN** the status area shows an error and the window remains usable

### Requirement: CH0/CH1 magnitude comparison traces

The GUI SHALL offer optional CH1-CH0 difference and CH1/CH0 ratio traces in dB
derived from the current magnitude bins, with visibility toggles and cursor
readouts; both SHALL be included in CSV exports.

#### Scenario: Magnitude math updates with frames

- **WHEN** a frame with CH0 at -6 dBFS and CH1 at -12 dBFS is displayed
- **THEN** the difference/ratio trace shows -6 dB and the readout agrees
- **AND** toggling the trace hides only that trace

### Requirement: Phase difference display

The GUI SHALL display CH1 minus CH0 phase difference in degrees in a phase plot
with a -180° to +180° axis when phase data is present, with visibility toggle
and cursor/peak phase readout. Frames without phase data SHALL hide the phase
view without errors.

#### Scenario: Synthetic 90° phase frame

- **WHEN** a spectrum frame with +90° CH1-CH0 phase at the peak is ingested
- **THEN** the phase plot and cursor readout show approximately +90°
- **AND** a v8 frame without phase hides the phase view cleanly
