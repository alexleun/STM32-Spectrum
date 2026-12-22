# Proposal

## Why

The firmware was already reduced to STM32-Spectrum, and M4 added the on-board
FFT/spectrum stream and PySide6 spectrum GUI. The host package, tests,
packaging, CI files and two OpenSpec specs still carry the inherited
17-channel STM32-DAQ application: DAQ trend viewer, capture session/recorder,
trigger engine, DIO/clock-sync commands, simulator, v4-v6 protocol handling,
legacy viewer packaging and DAQ specs. These files are unrelated to
STM32-Spectrum and keep stale commands, dependencies and maintenance burden.

## What Changes

- Remove inherited DAQ host modules and GUI: DAQ client, session/recorder,
  trigger, DIO/clock sync, timeline, units, interp, simulator, legacy PySide6
  window/viewer/ribbon/trend/channels/console/trigger/netcheck modules.
- Rewrite `protocol.py` and `tools/udp_receiver.py` for the two current
  formats only: protocol v7 raw 2-channel blocks (default) and protocol v8
  chunked spectrum frames.
- Rewrite `cli.py` as a spectrum-only CLI: `spectrum` (GUI), `info`, `status`,
  `rate`, `sig`, `config` (`--format/--rate/--fft/--window/--avg/--fps`).
- Keep stdlib `spectrum_client.py` (with its own error type), `spectrum_math.py`,
  `pidlock.py`/`paths.py`, PySide6 `spectrum_window.py`/`spectrum_app.py`.
- Remove legacy DAQ tests and v5/v6 fixtures; rewrite protocol/CLI tests for
  spectrum-only behavior.
- Rewrite host packaging and CI release steps for `STM32-Spectrum.exe` (spectrum
  GUI) + `daq.exe` CLI; remove legacy viewer/specs.
- Remove obsolete OpenSpec specs `daq-capture-session` and `daq-host-app`;
  add a spectrum-host-cli capability delta and a spectrum-only repository
  requirement.
- Update README/host README/RELEASE_NOTES/AGENTS/docs to remove references to
  retained legacy DAQ host/packaging.

## Capabilities

### New Capabilities

- `spectrum-host-cli`: spectrum-only command-line control/inspection/GUI launch.

### Modified Capabilities

- `project-documentation`: repository contains only STM32-Spectrum host code,
  packaging, tests and specs.

## Impact

- Removes most of `host/stm32daq`, `host/stm32daq/gui`, legacy tests and
  packaging files; rewrites protocol/CLI/tools/packaging/CI/docs.
- Firmware behavior and board protocol are unchanged.
