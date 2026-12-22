# Changelog

All notable changes to STM32-Spectrum are documented here. The project follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and uses semantic
versioning for the host package (`stm32-spectrum`); firmware versions are
listed alongside each release.

## [Unreleased]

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

[Unreleased]: https://github.com/alexleun/STM32-Spectrum/compare/v0.3.0...HEAD
[0.3.0]: https://github.com/alexleun/STM32-Spectrum/releases/tag/v0.3.0
