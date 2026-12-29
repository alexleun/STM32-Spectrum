# Proposal

## Why

Operators relaunching the production or HF GUI for a known measurement setup
must manually pick the saved project file after the window opens, which is
error-prone for scripted/desktop shortcuts. Separately, the waterfall History
axis always displayed the full configured history duration (for example one
hour) before that much data existed, stretching the first rows over the whole
axis and showing misleading timestamps until the configured window had fully
filled.

## What Changes

- Add `--config PATH` (alias `--project PATH`) to the production GUI, the HF
  GUI and the `stm32-spectrum spectrum|hf` GUI launchers to auto-load a saved
  `*.spectrum-project.json` project at startup; an explicit `--board` overrides
  the project board, and invalid/missing/wrong-GUI files show an error dialog
  and exit non-zero without retaining the data-port lock.
- Forward `--config` through the packaged CLI hand-off to
  `STM32-Spectrum.exe` / `STM32-Spectrum-HF.exe`.
- Make the waterfall history axis and image cover only the actually elapsed
  span of logged rows while a long history window is still filling; keep the
  full configured window when history is empty/single-row or once the logged
  span reaches the configured duration.
- Add CLI and offscreen GUI regression tests for both changes and document the
  startup option and waterfall axis behavior.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `spectrum-gui`: startup project/config loading plus truthful elapsed waterfall
  history axis while filling.
- `spectrum-high-frequency`: HF startup project/config loading plus the
  inherited elapsed waterfall history axis.
- `spectrum-host-cli`: `--config`/`--project` option and forwarding on the GUI
  launcher commands.

## Impact

- Host only; no firmware, wire-protocol or acquisition changes.
- `host/stm32spectrum/gui/spectrum_app.py`, `spectrum_hf_app.py`,
  `spectrum_window.py`, `cli.py`, their tests, README/host README/CHANGELOG docs.
- Existing behavior is unchanged when neither option is supplied and once the
  configured waterfall history has filled.
