# Spec Delta

## ADDED Requirements

### Requirement: Default and Auto set controls

The GUI SHALL provide Default and Auto buttons. Default SHALL restore default
analyzer/display settings, clear traces/markers and re-apply configuration if
connected. Auto SHALL reset to full span and fit the spectrum vertical range to
the current selected trace with at least 20 dB span.

#### Scenario: Default restores settings

- **WHEN** the operator changes rate/FFT/window/avg/fps/display options and clicks Default
- **THEN** rate=100000, FFT=4096, Hann, avg=4, fps=15, dBFS, linear axis, Full span and default checkbox states are restored
- **AND** traces/markers are cleared and status reports defaults restored

#### Scenario: Auto fits vertical scale

- **WHEN** a frame with peak -6 dBFS and floor -120 dBFS is displayed and Auto is clicked
- **THEN** the Y range encloses the trace with ~5 dB padding, at least 20 dB span, and Full x span is selected

### Requirement: Crosshair cursor

The GUI SHALL provide a Cursor toggle (default on) that draws vertical and
horizontal crosshair lines on the spectrum plot and shows frequency, CH0/CH1
dBFS and phase (when available) for the nearest bin. Disabling cursor SHALL
hide the lines and readout.

#### Scenario: Cursor follows mouse position

- **WHEN** cursor is enabled and the mouse moves over the spectrum plot
- **THEN** crosshair lines track the position and the readout shows frequency and calibrated channel levels

#### Scenario: Cursor disabled

- **WHEN** the Cursor checkbox is unchecked
- **THEN** crosshair lines are hidden and the readout shows Cursor: off

### Requirement: Selectable views

The GUI SHALL provide Spectrum view, Waterfall view and Marker view toggles
(default checked). Unchecking SHALL hide the corresponding plot/table (and
marker lines/labels) without discarding data; re-checking SHALL restore them.

#### Scenario: Hide and restore views

- **WHEN** Spectrum view, Waterfall view and Marker view are unchecked then checked again
- **THEN** the spectrum plot, waterfall plot, marker table/lines/labels hide and restore cleanly

### Requirement: Correct waterfall orientation

The waterfall SHALL display frequency on the X axis and history/time on the Y
axis, with newest history rows scrolling vertically.

#### Scenario: Waterfall image orientation

- **WHEN** a frame is ingested into the waterfall
- **THEN** the image uses row-major orientation with shape (history_rows, bins) so frequency maps to X and history to Y
