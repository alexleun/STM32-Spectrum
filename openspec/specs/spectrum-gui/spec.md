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

### Requirement: Next-highest peak marker

Peak Marker SHALL add the highest unmarked local peak on the selected CH0/CH1
trace: the first click adds M1 at the global peak; each subsequent click adds
M2, M3, ... at the next-highest distinct local peak, excluding bins within
three bins of existing markers on that channel. If no strict local peak exists,
the highest unmarked bin SHALL be used.

#### Scenario: Repeat Peak Marker for second-highest peak

- **WHEN** a frame has a highest peak at bin 205 and a second distinct peak at bin 410
- **THEN** the first Peak Marker click creates M1 at bin 205 and the second click creates M2 at bin 410
- **AND** the marker table shows M2's calibrated dBFS and delta relative to M1

#### Scenario: Sidelobe near existing marker is skipped

- **WHEN** a smaller local peak exists within three bins of an existing marker
- **THEN** the next Peak Marker click selects the next-highest peak outside that exclusion zone

#### Scenario: Marker limit remains enforced

- **WHEN** eight markers already exist and Peak Marker is clicked
- **THEN** no ninth marker is added and the status area shows the marker limit message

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

### Requirement: Standard menus and key-control toolbar

The GUI SHALL provide a Windows-style menu bar: File (Export CSV, Save
Screenshot, Exit), Setup (Show Controls Panel, Default Settings, Auto Set,
Clear Traces, Clear Markers), View (checkable Spectrum, Waterfall, Phase,
Marker Table, Legend, Cursor) and Help (About STM32-Spectrum). A visible top
toolbar SHALL contain Connect/Start, Stop, Default and Auto controls.

#### Scenario: Menu and toolbar available

- **WHEN** the spectrum window opens
- **THEN** File/Setup/View/Help menus and the Connect/Start, Stop, Default and Auto toolbar buttons are present and functional
- **AND** View menu checkable actions stay synchronized with their checkboxes

### Requirement: Dockable compact setup panel

The analyzer, display, trace, marker and view controls SHALL be arranged in a
compact right-side dockable, scrollable setup panel rather than multiple
full-width rows over the plots. The panel SHALL be movable/floatable and
toggleable from the Setup menu.

#### Scenario: Control panel visible and toggleable

- **WHEN** the operator unchecks Setup > Show Controls Panel
- **THEN** the controls dock hides and the plot area expands; re-checking restores it

### Requirement: Custom frequency display range

The GUI SHALL provide frequency start/stop controls (kHz) and a Full span button
to set the displayed frequency range. The selected range SHALL apply to the
spectrum and phase plots (linear or log axis) and waterfall frequency axis and
SHALL persist across incoming frames; Default/Auto SHALL restore full span.

#### Scenario: Display 10-50 kHz range

- **WHEN** the operator sets Start=10 kHz and Stop=50 kHz
- **THEN** spectrum, phase and waterfall X axes show 10 kHz..50 kHz
- **AND** Full span restores 0..current Nyquist

### Requirement: Marker overlays independent of marker table

Peak Marker and click-to-add markers SHALL work and remain visible on the
spectrum plot when only Spectrum view is enabled (waterfall and marker table
hidden); the Marker table toggle SHALL only hide/show the table.

#### Scenario: Only spectrum view enabled

- **WHEN** Waterfall view and Marker table are unchecked and the operator clicks Peak Marker
- **THEN** a marker is added, its marker line/label is visible on the spectrum, and the hidden marker table is updated

### Requirement: Automatic frequency readout units

The GUI SHALL automatically format frequency readouts using Hz below 1 kHz,
kHz below 1 MHz and MHz at or above 1 MHz. Marker labels, marker table cells,
cursor, peak and status readouts SHALL use this formatting; signed frequency
deltas SHALL retain their sign.

#### Scenario: Marker table uses automatic units

- **WHEN** markers are added at 5.005 kHz and 1.350 MHz
- **THEN** the marker table displays `5.005 kHz` and `1.350 MHz`
- **AND** marker labels, cursor and peak readouts use the matching unit

#### Scenario: Signed delta formatting

- **WHEN** a marker delta is zero Hz or a positive/negative offset in kHz
- **THEN** the delta cell shows `0.0 Hz` or the signed value with its unit

### Requirement: Selectable markers with individual deletion

The GUI SHALL allow selecting a marker row in the marker table. The selected
marker's plot line SHALL be highlighted, and the Delete marker button or Delete
key SHALL remove only that marker. Clear markers SHALL continue to remove all
markers.

#### Scenario: Delete one selected marker

- **WHEN** two markers exist and the operator selects the second marker row and clicks Delete marker
- **THEN** only that marker is removed and the remaining marker is renumbered M1
- **AND** the table, plot markers and M1-relative deltas refresh

#### Scenario: Delete key and no selection

- **WHEN** a marker row is selected and Delete is pressed
- **THEN** the selected marker is removed
- **AND** Delete marker is disabled when no row is selected

### Requirement: Project settings save and load

The production GUI SHALL save and load a versioned project JSON file containing
connection address, analyzer settings, display/range/trace/view controls and
markers. Loading SHALL validate the file, restore all settings and markers, and
reconfigure the board when connected without leaving the stream stopped; invalid
files SHALL show an error without changing current state.

#### Scenario: Round-trip project settings

- **WHEN** the operator changes analyzer, display, range, trace, view and marker settings and saves a project, then loads it after changing them again
- **THEN** all controls, markers, trace toggles/average window and frequency range are restored
- **AND** if streaming, the board is reconfigured and streaming resumes

#### Scenario: Invalid or incompatible project

- **WHEN** the operator loads malformed JSON, an unsupported version, or an HF-GUI project into the production GUI
- **THEN** a visible status error is shown
- **AND** existing controls, markers, reference and streaming state remain unchanged

#### Scenario: Save and load with no current frame

- **WHEN** a project is saved before any frame arrives and later loaded
- **THEN** all project settings and marker annotations are restored, with marker table/graphics updating when a frame is available

### Requirement: Reference capture save and load

The production GUI SHALL save the current spectrum frame as a versioned
reference-capture JSON file and load it as a toggleable reference overlay. The
capture SHALL preserve metadata, CH0/CH1 magnitude codes and optional phase;
display SHALL use frequency-bin spacing and respect dBFS/dBc and log-axis
settings. Clear Reference SHALL remove the overlay; save/load errors SHALL be
visible and leave live data unchanged.

#### Scenario: Save, load and toggle reference

- **WHEN** a frame is displayed and saved as a reference capture, then loaded in the same or a later session
- **THEN** dashed reference curve(s) for available CH0/CH1 channels appear on the frequency axis
- **AND** the Reference checkbox hides/shows them and Clear Reference removes them
- **AND** the status/readout reflects the reference metadata

#### Scenario: Reference scaling and log axis

- **WHEN** the operator switches between dBFS/dBc scale or linear/log frequency axis with a reference loaded
- **THEN** reference curves redraw consistently with live scaling and omit bin 0 on the log axis

#### Scenario: Save without frame or corrupt reference

- **WHEN** saving with no frame or loading a malformed/incompatible reference file
- **THEN** a visible status error is shown and any existing reference and live stream remain unchanged

#### Scenario: Reference with different rate or FFT

- **WHEN** a loaded reference was captured with a different sample rate or FFT size than the live stream
- **THEN** the reference renders using its saved bin spacing without crashing and metadata is reported

### Requirement: Custom channel names

The production GUI SHALL let the operator rename live and reference channels
from Setup > Rename Channels, persist names in project files, and reflect them
in channel checkboxes, legend labels, peak/cursor readouts, marker table cells
and marker labels. Default SHALL restore default names; empty names SHALL be
rejected.

#### Scenario: Rename channels

- **WHEN** the operator renames CH0 to DUT, CH1 to Monitor and reference channels to Golden names
- **THEN** checkboxes, legend entries, peak/cursor readouts and existing/future marker labels/table cells use the new names
- **AND** saving and loading a project restores the custom names

#### Scenario: Invalid or default names

- **WHEN** a project contains an empty channel name or the operator clicks Default
- **THEN** an empty name is rejected and Default restores the standard channel names

### Requirement: Markers on reference channels

The production GUI SHALL provide a marker-channel selector for live CH0/CH1 and
reference CH0/CH1. Reference markers SHALL be computed from the loaded capture's
metadata and bin spacing, support Peak marker and click-to-add, and participate
in M1-relative delta comparisons (including live-vs-reference). Project files
SHALL persist the selected marker channel and reference marker annotations.

#### Scenario: Compare live CH0 against reference with markers

- **WHEN** a live CH0 marker and a reference CH0 marker are placed at the same bin
- **THEN** the marker table shows the live/reference channel names and delta frequency near 0 and delta dB equal to reference minus live

#### Scenario: Reference marker without reference loaded

- **WHEN** the selected marker channel is a reference channel and no capture is loaded
- **THEN** adding a marker shows a visible status error and does not add a marker

### Requirement: Quick-access toolbar controls

The production GUI SHALL provide quick-access toolbar buttons for Peak marker,
channel display enable/disable (CH0/CH1/reference), view enable/disable
(Spectrum/Waterfall/Markers/Phase) and Max hold/Min hold enable/disable. Buttons
SHALL stay synchronized with their panel checkboxes, use custom channel names,
and reflect project load, Default reset and reference availability.

#### Scenario: Toolbar toggles synchronize with controls

- **WHEN** the operator clicks the CH1 display, Waterfall view, Max hold or Min hold toolbar buttons
- **THEN** the matching panel checkbox and plot/trace state toggle
- **AND** changing the panel checkbox updates the toolbar button state

#### Scenario: Toolbar reference and marker buttons

- **WHEN** a reference capture is loaded, then Clear Reference is used
- **THEN** the reference toolbar button becomes enabled/checked on load, toggles reference curves, and becomes disabled on clear
- **AND** the toolbar Peak marker button adds a marker on the selected marker channel and reflects renamed channel labels

#### Scenario: Toolbar state after project load

- **WHEN** a project is loaded with channels/views/traces disabled or enabled
- **THEN** all quick-access toolbar buttons reflect the restored checkbox states

### Requirement: Waterfall history, timestamps and persistence

The production GUI SHALL provide adjustable waterfall history duration (1–86400
s), timestamp display toggle and Save/Load/Clear waterfall log files. Bounded
history SHALL keep timestamped rows, trim by the history window, adaptively
decimate long logs while preserving the newest timestamp, and validate
versioned gzip-JSON files without changing current history on errors.

#### Scenario: History duration and timestamps

- **WHEN** the operator sets history to 120 s and ingests timestamped frames
- **THEN** the waterfall Y range spans -120..0 s
- **AND** the Timestamps toggle switches between absolute clock labels and relative seconds
- **AND** switching CH0/CH1 shows each stored channel's history rows

#### Scenario: Save and load long waterfall log

- **WHEN** a logged waterfall is saved, cleared and loaded again
- **THEN** rows, timestamps, history duration and sample-rate/FFT metadata are restored
- **AND** corrupt or wrong-GUI files show an error and preserve the existing history

#### Scenario: Long history decimation

- **WHEN** more rows arrive than the bounded history capacity supports
- **THEN** history decimates older rows while preserving the newest timestamp and configured time span

### Requirement: Waterfall colour map and legend

The production GUI SHALL colour the waterfall using a selectable colour map
(default turbo, plus viridis/plasma/inferno/jet/grayscale) and display a
toggleable dBFS colour legend. Waterfall view and colour-legend visibility
SHALL be independently controllable, and waterfall settings SHALL persist in
project files.

#### Scenario: Select colours and toggle legend

- **WHEN** a colourful colour map is selected
- **THEN** the waterfall lookup table and legend colours update
- **AND** unchecking Color legend hides only the legend; turning Waterfall view off hides the waterfall panel and legend together

#### Scenario: Waterfall settings in project

- **WHEN** history time, timestamps, colour map and legend are changed, then saved and loaded as a project
- **THEN** all waterfall settings and visibility restore with the project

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

### Requirement: Startup project/config loading

The production GUI and its `stm32-spectrum spectrum` launcher SHALL accept
`--config PATH` (alias `--project PATH`) to load a saved
`*.spectrum-project.json` at startup before the window is shown, restoring
connection, analyzer, display, trace, marker and compensation settings. An
explicit `--board` SHALL override the project board. A missing, malformed or
wrong-GUI config file SHALL show an error dialog and exit non-zero without
leaving a window open or retaining the data-port PID lock.

#### Scenario: Launch with a saved project

- **WHEN** the operator launches the production GUI with `--config PATH` (or `--project PATH`) pointing to a valid production project
- **THEN** the window opens with the project's analyzer, display, range, trace, marker, waterfall and compensation settings applied
- **AND** an explicitly supplied `--board` overrides the board address stored in the project

#### Scenario: Invalid or missing startup config

- **WHEN** the operator launches the GUI with a config path that does not exist, is malformed or belongs to the HF GUI
- **THEN** an error dialog reports the failure and the process exits non-zero
- **AND** no GUI window remains open and the data-port PID lock is released

### Requirement: Waterfall history axis while filling

While the configured waterfall history window is still filling, the production
GUI SHALL size the waterfall history axis and image to the elapsed span of
logged timestamped rows instead of the full configured duration. An empty or
single-row history SHALL keep the full configured window, and the full
configured duration SHALL appear once the logged span reaches it.

#### Scenario: History axis grows while filling

- **WHEN** history is configured to 3600 s and ingested timestamped rows span only 30 s
- **THEN** the waterfall Y range spans -30..0 s with matching image height
- **AND** the absolute clock labels at the top and bottom are the latest and earliest row timestamps

#### Scenario: Empty or single-row history keeps full window

- **WHEN** history is configured to 3600 s and no rows or only one row exist
- **THEN** the waterfall Y range spans -3600..0 s

#### Scenario: Full history restores configured window

- **WHEN** history is configured to 3600 s and ingested rows span at least 3600 s
- **THEN** the waterfall Y range spans -3600..0 s
