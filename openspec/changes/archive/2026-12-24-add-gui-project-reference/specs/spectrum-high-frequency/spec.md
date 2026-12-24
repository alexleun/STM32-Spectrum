# Spec Delta

## ADDED Requirements

### Requirement: HF project settings save and load

The HF GUI SHALL save and load a versioned project JSON file for its profile
(mode/clock/rate/resolution), analyzer, display, range, trace, view settings and
markers. Loading SHALL restore all controls, dynamic Nyquist limits and markers,
and apply the profile/analyzer to a connected HF board while preserving stream
state; wrong-GUI or invalid files SHALL show an error without changing current
state.

#### Scenario: HF project round trip

- **WHEN** the operator configures an HF profile such as 7.2 MSPS experimental, changes analyzer/display/trace/view settings and markers, saves the project, then loads it after resetting defaults
- **THEN** profile, ADC resolution, analyzer controls, dynamic frequency limits, range, trace toggles/average window and markers are restored
- **AND** if connected or streaming, the HF board receives the profile/analyzer commands once and streaming resumes

#### Scenario: Wrong-GUI or malformed HF project

- **WHEN** the operator loads a production-GUI project or malformed JSON into the HF GUI
- **THEN** a visible status error is shown
- **AND** HF controls, markers, reference and streaming state remain unchanged

### Requirement: HF reference capture overlay

The HF GUI SHALL save the current CH0 spectrum frame as a versioned
reference-capture JSON file and load it as a toggleable CH0 reference overlay
with frequency span up to Nyquist. The overlay SHALL use saved bin spacing and
respect dBFS/dBc and log-axis settings independently of `CH0 live` visibility.
Clear Reference SHALL remove it; save/load errors SHALL be visible and keep the
live stream unchanged.

#### Scenario: Save and load CH0 reference

- **WHEN** a CH0 frame is displayed, saved as a reference capture and later loaded in the HF GUI
- **THEN** a dashed CH0 reference curve appears on the frequency axis with metadata status
- **AND** the Reference checkbox hides/shows it, and Clear Reference removes it
- **AND** turning `CH0 live` off hides only the live trace while the reference remains visible when enabled

#### Scenario: HF reference errors

- **WHEN** saving without a frame or loading a corrupt/wrong-capture file
- **THEN** a visible status error is shown and the existing reference and stream remain unchanged

### Requirement: HF channel names and reference markers

The HF GUI SHALL let the operator rename CH0 and reference CH0 from Setup >
Rename Channels, persist names/marker-channel selection in project files, and
provide a marker-channel selector for live CH0 and reference CH0. Reference
markers SHALL use the loaded capture's metadata/bin spacing and support
live-vs-reference delta comparisons.

#### Scenario: HF live vs reference marker

- **WHEN** live CH0 and reference CH0 markers are placed at the same bin
- **THEN** the marker table shows the custom live/reference channel names and delta dB equal to reference minus live
- **AND** the marker-channel selector restores its saved reference selection after project load

### Requirement: HF quick-access toolbar controls

The HF GUI SHALL provide quick-access toolbar buttons for Peak marker,
CH0/reference display enable/disable, Spectrum/Waterfall/Markers view
enable/disable and Max hold/Min hold enable/disable. Buttons SHALL stay
synchronized with their panel checkboxes, use custom channel names, and reflect
project load, Default reset and reference availability.

#### Scenario: HF toolbar controls synchronize

- **WHEN** the operator toggles CH0 display, Waterfall view, Max/Min hold or the reference toolbar button after loading a capture
- **THEN** the matching panel checkbox, curve/plot visibility and trace state toggle and stay synchronized
- **AND** the toolbar Peak marker button adds a marker on the selected live or reference channel

### Requirement: HF waterfall history and colours

The HF GUI SHALL store CH0-only timestamped waterfall history with adjustable
history duration (1–86400 s), absolute/relative timestamp axis toggle, gzip-JSON
Save/Load/Clear logs, selectable colour maps and a toggleable dBFS colour
legend, with settings persisted in HF project files.

#### Scenario: HF waterfall log round trip

- **WHEN** CH0 frames are logged at 5.4 MSPS, saved, cleared and loaded again
- **THEN** the CH0 rows, timestamps, history duration and metadata restore with the chosen colour map and legend visibility
- **AND** corrupt or production-GUI waterfall files show an error and preserve existing HF history
