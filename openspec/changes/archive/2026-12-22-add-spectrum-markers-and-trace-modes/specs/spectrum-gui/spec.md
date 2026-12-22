# Spec Delta

## ADDED Requirements

### Requirement: Numbered markers and calibrated deltas

The GUI SHALL support up to eight numbered markers placed by peak search or
plot click on the chosen CH0/CH1 trace. Each marker SHALL report parabolic
interpolated frequency and calibrated dBFS; markers after M1 SHALL show delta
frequency and delta dB relative to M1 using calibrated trace values. Markers
SHALL be clearable and capped at eight.

#### Scenario: Peak marker and delta

- **WHEN** a frame with CH0 peak -6 dBFS at bin 205 and CH1 peak -12 dBFS at bin 205 is displayed
- **THEN** Peak Marker on CH0 creates M1 near 5.005 kHz and -6.00 dBFS
- **AND** adding an M2 marker on CH1 at the same bin reports delta frequency near 0 and delta dB near -6

#### Scenario: Marker cap and clear

- **WHEN** eight markers exist and another is requested, then Clear markers is used
- **THEN** the ninth request is refused with a visible status message and all markers/graphics/tables are removed by Clear markers

### Requirement: Max/min hold traces

The GUI SHALL maintain per-channel per-bin maximum-hold and minimum-hold traces
in calibrated dBFS over incoming frames, with independent visibility toggles
and a clear/reset action that also restores the trace curves.

#### Scenario: Hold captures extremes

- **WHEN** two frames at the same bin report -6 dBFS then -12 dBFS
- **THEN** Max hold shows -6 dBFS and Min hold shows -12 dBFS
- **AND** Clear traces resets both traces

### Requirement: Average trace over frames

The GUI SHALL maintain a per-channel linear-power average trace over a rolling
window of 1–256 received frames (default 16), with visibility toggle and clear
action. The averaged dBFS SHALL be computed from mean linear power, not mean dB.

#### Scenario: Linear-power average

- **WHEN** frames with -6 dBFS and -12 dBFS are accumulated with an average window of at least 2
- **THEN** the average trace reports 10*log10((10^(-0.6)+10^(-1.2))/2) dBFS
- **AND** changing the window to 1 leaves only the latest frame

### Requirement: Marker/trace export

CSV export SHALL include marker metadata comments (channel, frequency, dBFS and
M1-relative deltas when applicable) and max/min/average trace columns for the
selected trace channel.

#### Scenario: Export includes markers and traces

- **WHEN** markers and traces are active and Export CSV is used
- **THEN** the CSV includes marker metadata lines and max_hold_dbfs, min_hold_dbfs, avg_dbfs columns
