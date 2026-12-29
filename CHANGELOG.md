# Changelog

All notable changes to STM32-Spectrum are documented here. The project follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and uses semantic
versioning for the host package (`stm32-spectrum`); firmware versions are
listed alongside each release.

## [Unreleased]

### Added

- Both GUIs and the `stm32-spectrum spectrum|hf` launchers accept `--config PATH`
  (alias `--project PATH`) to auto-load a saved `*.spectrum-project.json` at
  startup, including connection, analyzer, display, trace, marker and
  compensation settings; an explicit `--board` overrides the project board and
  invalid/missing config files show an error dialog and exit non-zero.

### Fixed

- Waterfall history axis in both GUIs now shows only the actually logged
  elapsed span while a long history window (e.g. 3600 s) is still filling,
  instead of displaying the full configured window and stretching the first
  rows across it; the axis reaches the configured duration once the window
  is full.

### Changed

- Nothing yet.

## [0.6.0] - 2026-12-24

### Added

- Max hold response calibration (`*.spectrum-response.json`) and adjustable
  frequency-response compensation: save raw Max hold, load/clear calibration,
  reference mode (max/fixed/frequency), strength, offset, smoothing and
  max boost/cut clamps; corrected live spectrum/readouts/markers/traces/CSV
  while raw frames/reference/waterfall remain untouched; compensation settings
  and embedded calibration persist in project files.
- Added `docs/QUICK_COMMANDS.md` quick command reference.

## [0.5.0] - 2026-12-24

### Added

- Project save/load in both GUIs (`*.spectrum-project.json`): restores all
  connection, analyzer/profile, display/range, trace, view and marker settings
  with validation and board reconfiguration when connected.
- Reference capture save/load/clear (`*.spectrum-ref.json`) in both GUIs:
  overlays previously captured CH0/CH1 (or HF CH0) spectra as toggleable dashed
  reference curves with metadata, dBFS/dBc and log-axis handling.
- Channel renaming via Setup > Rename Channels for live and reference channels,
  persisted in project files and reflected across checkboxes, legends, readouts
  and markers.
- Marker-channel selector (live and reference channels) with reference-marker
  readings/bin spacing, Peak/click reference markers and live-vs-reference
  marker delta comparisons.
- Quick-access toolbar buttons for Peak marker, channel display
  (CH0/CH1/Ref production, CH0/Ref HF), views (Spectrum/Waterfall/Markers/Phase)
  and Max/Min hold, synchronized with panel checkboxes and custom names.
- Configurable waterfall history duration (1–86400 s), timestamp axis toggle,
  colourful selectable colour maps, toggleable dBFS colour legend, adaptive
  bounded history for long logging, and compressed Save/Load/Clear waterfall
  logs (`*.spectrum-waterfall.json.gz`); waterfall settings persist in projects.

### Changed

- `README.md`, `host/README.md` and release notes document project and
  reference-capture workflows.

## [0.4.0] - 2026-12-23

### Added
- Single-channel High-Frequency firmware variant (`build.cmd -Hf` /
  `SPECTRUM_HF_SINGLE`): default 5.4 MSPS ADC1+2+3 triple-interleaved /
  2.7 MHz Nyquist spectrum with FFT 1024; 3.6/4.8 MSPS dual-interleaved
  fallbacks and experimental 7.2 MSPS / 3.6 MHz profile.
- Cloned single-channel High-Frequency PySide6 GUI (`stm32-spectrum hf`,
  `STM32-Spectrum-HF.exe`) with CH0-only spectrum/waterfall/markers, kHz
  marker table, in-plot marker labels, dynamic frequency range up to Nyquist
  (2700/3600 kHz) and CSV/PNG export.
- Frequency readouts/marker table/cursor/peak labels auto-select Hz / kHz / MHz
  units across both GUIs.
- HF GUI `CH0 live` toggle allows hiding the live CH0 trace so only Max/Min/
  Average traces remain visible.
- Production GUI fixes: dynamic frequency spin limits, keyboard entry, in-plot
  marker label anchoring and range-limited Peak Marker.
- Marker table supports selecting a marker row, deleting only that marker via
  the Delete marker button or Delete key, and highlights the selected marker.

### Changed
- Host v8/v9 decoder accepts extended trial/HF sample rates; test updated.

## [0.3.0] - 2026-12-22

First public release: firmware **1.3.0** and host package **0.3.0**.

### Added

- On-board FFT spectrum analyzer for 1024/2048/4096-point real FFTs with Hann,
  Blackman-Harris and flat-top windows, DC removal, exponential averaging and
  configurable 1–50 fps update rate.
- Protocol v9 spectrum chunks with calibrated CH0/CH1 dBFS magnitudes and
  CH1-CH0 phase in 0.01°; protocol v8 magnitude-only frames remain accepted by
  the host.
- PySide6 Windows 11 spectrum GUI with dual-channel overlay, dBFS/dBc scaling,
  linear/log frequency axis, custom Frequency Start/Stop range and Full span,
  compact dockable Setup & Display panel, standard File/Setup/View/Help menus
  and toolbar (Connect & Start, Stop, Default, Auto).
- GUI crosshair cursor with frequency/dBFS/phase readout, Spectrum/Waterfall/
  Phase/Marker table view toggles, CH1-CH0 and CH1/CH0 math traces, CH0/CH1
  waterfall and phase plot.
- Up to eight numbered markers with calibrated parabolic dB and M1-relative
  deltas, next-peak marker cycling, click-to-add markers, per-channel Max Hold,
  Min Hold and linear-power Average traces, CSV export and PNG screenshots.
- Spectrum-only host CLI (`stm32-spectrum`) and portable Windows packages
  (`STM32-Spectrum.exe`, `stm32-spectrum-cli.exe`).
- Raw v7 bench tools (`tools/udp_receiver.py`, `tools/spectrum_check.py`) that
  automatically switch a spectrum-mode board back to `FORMAT RAW`.
- Open-source repository documentation: security policy, code of conduct,
  contributing guide, issue/PR templates, changelog, protocol/ADC/pinout/board
  references and M5 analog front-end design plan.

### Changed

- Completed the spectrum-only fork of STM32-DAQ: removed the inherited
  17-channel DAQ firmware, host modules, packaging and stale host helper
  scripts. Firmware boots directly into the dual-channel spectrum path.
- Renamed the host package/import to `stm32spectrum` and the CLI command to
  `stm32-spectrum`, keeping coexistence with STM32-DAQ (`stm32daq`/`daq`).
- Reworked the GUI layout to reduce control clutter and expose the main
  acquisition actions on an always-visible toolbar.

### Fixed

- Waterfall orientation now displays frequency on X and history/time on Y
  (`ImageItem(axisOrder="row-major")`).
- Peak Marker and click-to-add markers work and remain visible when only the
  Spectrum view is displayed; hiding the marker table no longer hides markers.
- Custom frequency range persists across incoming frames in spectrum, phase
  and waterfall plots.

### Verification

- Host test suite: 56 tests passing (protocol v7/v8/v9, client/reassembly,
  CLI, math, PID lock, trace/marker math, offscreen PySide6 GUI).
- Bench verification on NUCLEO-F746ZG at 100 kSPS–1 MSPS with 0 drops; see
  [README.md](README.md) and [RELEASE_NOTES.md](RELEASE_NOTES.md).
- OpenSpec: all capability specs pass strict validation.

[Unreleased]: https://github.com/alexleun/STM32-Spectrum/compare/v0.6.0...HEAD
[0.6.0]: https://github.com/alexleun/STM32-Spectrum/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/alexleun/STM32-Spectrum/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/alexleun/STM32-Spectrum/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/alexleun/STM32-Spectrum/releases/tag/v0.3.0
