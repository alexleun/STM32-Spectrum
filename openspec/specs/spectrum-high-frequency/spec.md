# spectrum-high-frequency Specification

## Purpose

Defines the single-channel maximum-SPS High-Frequency firmware variant and its
cloned CH0-only PySide6 High-Frequency GUI, including profile controls,
extended frequency range up to Nyquist, marker/export behavior and packaging.

## Requirements

### Requirement: Single-channel maximum-SPS firmware variant

The firmware SHALL provide an opt-in single-channel high-frequency build
variant for CH0 = PA3/IN3 using ADC1+ADC2+ADC3 triple interleaved mode with
on-board spectrum analysis. Its default maximum sustainable profile SHALL be
5.4 MSPS aggregate (27 MHz ADC clock); a 7.2 MSPS/36 MHz profile SHALL be
selectable but marked experimental. Production dual-channel firmware defaults
SHALL remain unchanged.

#### Scenario: HF firmware boots single channel max SPS

- **WHEN** the HF firmware variant boots on the trial board
- **THEN** `HELLO`/`STATUS` report triple-interleaved single-channel mode,
  5.4 MSPS aggregate rate and 27 MHz ADC clock
- **AND** on-board v9 spectrum frames arrive with CH0 as the authoritative
  single-channel spectrum

#### Scenario: HF profile selection is truthful

- **WHEN** the operator selects dual-interleaved (3.6/4.8 MSPS),
  triple-interleaved or experimental 7.2 MSPS while idle
- **THEN** the board applies the mode/clock/rate and reports actual mode, ADC
  clock, resolution and aggregate rate
- **AND** configuration changes are refused while streaming

### Requirement: Cloned single-channel high-frequency GUI

The host SHALL provide a separate cloned PySide6 High-Frequency GUI launched by
`stm32-spectrum hf` or `python -m stm32spectrum.gui.spectrum_hf_app`. It SHALL
show CH0-only spectrum, waterfall, markers, traces and readouts, hide CH1,
phase, difference/ratio and CH1-waterfall controls, hold the shared data-port
PID lock, and leave the existing dual-channel GUI unchanged.

#### Scenario: Launch HF GUI and configure board

- **WHEN** the operator runs `stm32-spectrum hf --board 192.168.1.61 --data-port 5002`
- **THEN** the window sends HF mode/clock/resolution/rate and analyzer
  configuration, starts streaming and displays CH0-only spectrum/waterfall
- **AND** a second instance is refused by the data-port PID lock

#### Scenario: Single-channel UI only

- **WHEN** the HF window is inspected
- **THEN** CH1, phase plot, difference/ratio traces and CH1 waterfall options
  are absent, and markers/traces operate on CH0

### Requirement: HF frequency range and markers up to Nyquist

The HF GUI SHALL provide dynamic frequency Start/Stop controls up to active
Nyquist (1800/2700/3600 kHz at 3.6/5.4/7.2 MSPS), Full span, in-plot marker
anchoring, range-limited Peak Marker and automatic Hz/kHz/MHz frequency
formatting. Marker rows SHALL be selectable for individual deletion; Clear
markers removes all.

#### Scenario: Select high-frequency range

- **WHEN** the 5.4 MSPS profile is active and Start=10 kHz, Stop=2700 kHz
- **THEN** the spectrum and CH0 waterfall display 10–2700 kHz
- **AND** Peak Marker only selects peaks within that range
- **AND** marker table frequency/delta columns display automatic Hz/kHz/MHz units

#### Scenario: Max span at 5.4 MSPS

- **WHEN** the operator clicks Full span on the 5.4 MSPS profile
- **THEN** Start=0 kHz and Stop=2700 kHz

#### Scenario: HF marker selection and deletion

- **WHEN** two CH0 markers exist and the operator selects one marker row and deletes it
- **THEN** only the selected marker is removed and remaining markers are renumbered and redrawn

### Requirement: HF GUI tests, packaging and documentation

The HF variant SHALL be covered by offscreen GUI/profile tests, include a
portable `STM32-Spectrum-HF.exe` packaging target and update host/release
documentation without changing existing production GUI behavior.

#### Scenario: HF package and docs

- **WHEN** the portable release is built
- **THEN** it contains `STM32-Spectrum-HF.exe` alongside the existing
  `STM32-Spectrum.exe` and `stm32-spectrum-cli.exe`
- **AND** tests and documentation cover `stm32-spectrum hf` and HF firmware
  build/flash commands

### Requirement: HF live CH0 trace toggle

The HF GUI SHALL provide a `CH0 live` checkbox (default checked) that controls
visibility of the live CH0 spectrum trace independently of the Max hold, Min
hold and Average trace toggles. Unchecking it SHALL leave selected hold/average
traces visible.

#### Scenario: Show only hold and average traces

- **WHEN** Max hold is enabled and `CH0 live` is unchecked
- **THEN** the live CH0 curve is hidden and the Max hold trace remains visible
- **AND** re-checking `CH0 live` restores the live CH0 curve

#### Scenario: Default restores CH0 live

- **WHEN** the operator clicks Default
- **THEN** `CH0 live` is checked again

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

### Requirement: HF startup project/config loading

The HF GUI and `stm32-spectrum hf` launcher SHALL accept `--config PATH`
(alias `--project PATH`) to load a saved HF `*.spectrum-project.json` at
startup before showing the window. An explicit `--board` SHALL override the
project board. Missing, malformed or wrong-GUI files SHALL show an error dialog
and exit non-zero without retaining the window or data-port PID lock.

#### Scenario: Launch HF GUI with a saved project

- **WHEN** the operator launches the HF GUI with `--config PATH` (or `--project PATH`) pointing to a valid HF project
- **THEN** the window opens with the project's profile, analyzer, display, range, trace, marker, waterfall and compensation settings applied
- **AND** an explicitly supplied `--board` overrides the board address stored in the project

#### Scenario: Invalid or missing HF startup config

- **WHEN** the operator launches the HF GUI with a config path that does not exist, is malformed or belongs to the production GUI
- **THEN** an error dialog reports the failure and the process exits non-zero
- **AND** no GUI window remains open and the data-port PID lock is released

### Requirement: HF waterfall history axis while filling

While the configured waterfall history window is still filling, the HF GUI
SHALL size the waterfall history axis and image to the elapsed span of logged
CH0 timestamped rows instead of the full configured duration, and SHALL show
the full configured duration once the logged span reaches it.

#### Scenario: HF waterfall axis grows while filling

- **WHEN** history is configured to 3600 s and ingested timestamped CH0 rows span only 45 s
- **THEN** the waterfall Y range spans -45..0 s with matching image height
- **AND** once the logged rows span at least 3600 s the Y range spans -3600..0 s
