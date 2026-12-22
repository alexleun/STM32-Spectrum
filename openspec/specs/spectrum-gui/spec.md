# spectrum-gui Specification

## Purpose

Defines the PySide6 desktop spectrum GUI: connection, analyzer controls,
dual-channel spectrum plotting, peak/THD readouts and waterfall history.

## Requirements

### Requirement: PySide6 spectrum desktop window

The host application SHALL provide a PySide6 desktop window launched by
`daq spectrum` (or `python -m stm32daq.gui.spectrum_app`) that connects to a
board over UDP, configures `FORMAT SPECTRUM`, and displays CH0/CH1 spectrum
frames. The window SHALL hold the UDP data-port PID lock while open and SHALL
release it on exit.

#### Scenario: Launch and connect

- **WHEN** the operator runs `daq spectrum --board 192.168.1.60 --data-port 5002`
- **THEN** the window opens, connects to the board, sends `FORMAT SPECTRUM`, `FFT`, `WINDOW`, `AVG`, `FPS` and `RATE`, and starts the stream
- **AND** the status area shows connection, rate, FFT size, window, average, fps and packet/frame counters

#### Scenario: Second instance is refused

- **WHEN** another spectrum window or capture owns the data-port PID lock
- **THEN** launch fails with a visible lock error without stealing the port

### Requirement: Spectrum plot and markers

The window SHALL plot both channels as magnitude versus frequency using a
linear or log frequency axis with dBFS/dBc vertical units, span/zoom controls,
and peak/THD readouts. It SHALL show channel overlay/visibility and cursor
frequency/amplitude.

#### Scenario: Tone displayed

- **WHEN** a 5 kHz PA4 tone is streamed with 4096-point Hann FFT at 100 kSPS
- **THEN** both CH0 and CH1 curves show a peak near 5 kHz and the peak readout lists frequency and dBFS
- **AND** changing CH1 visibility hides only CH1

#### Scenario: Span and scale

- **WHEN** the operator selects a 0-50 kHz span or log frequency axis
- **THEN** the plot updates its axis range without requiring a new capture

### Requirement: Analyzer controls

The window SHALL provide controls for sample rate (100000/200000/500000/
1000000), FFT size (1024/2048/4096), window (Hann/Blackman-Harris/flat-top),
averaging 1-64 and fps 1-50. Controls SHALL be applied while stopped (the
window stops streaming, sends config commands, then restarts), and errors SHALL
be shown to the operator without crashing.

#### Scenario: Change analyzer settings

- **WHEN** the operator changes FFT size to 2048 and window to flat-top
- **THEN** the window stops, sends the commands, restarts streaming and the next frames show 1025 bins and the new window metadata

### Requirement: Waterfall history

The window SHALL maintain a scrolling waterfall/sonogram history for the
selected channel with frequency on X, time on Y and dB amplitude as color, and
SHALL let the operator select CH0 or CH1.

#### Scenario: Waterfall updates with frames

- **WHEN** spectrum frames arrive at 10-20 fps
- **THEN** the waterfall appends one row per frame for the selected channel and keeps bounded history without blocking the GUI thread

### Requirement: GUI tests and offscreen smoke

The test suite SHALL verify protocol/client reassembly, peak/THD calculation,
controls/validation and GUI construction/update offscreen without hardware.

#### Scenario: Offscreen frame update

- **WHEN** a synthetic spectrum frame is fed to the window in Qt offscreen mode
- **THEN** the plot, peak readout and waterfall update without errors
