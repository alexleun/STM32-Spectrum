# Spec Delta

## ADDED Requirements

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
